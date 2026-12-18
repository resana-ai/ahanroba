from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.campaigns import replies as replies_mod
from ahanroba_api.campaigns.lifecycle import issue_token, link_set, stop_active_enrollments
from ahanroba_api.campaigns.messages import org_name, primary_provenance, provenance_for
from ahanroba_api.container import Services
from ahanroba_api.db import set_tenant
from ahanroba_api.domain import texts
from ahanroba_api.domain.enums import (
    CampaignGoal,
    ContactType,
    DsrKind,
    LawfulBasis,
    PreferenceSource,
    PreferenceState,
    SourceType,
    TimelineKind,
)
from ahanroba_api.domain.replies import ONE_TAP, Classification
from ahanroba_api.models import (
    Campaign,
    ContactPoint,
    ContactPreference,
    Enrollment,
    PreferenceToken,
    Provenance,
    TalentRecord,
)
from ahanroba_api.schemas.public import (
    AckOut,
    ChannelChange,
    ChannelPreference,
    DataRequestOut,
    EmailLinkRequest,
    GiveConsent,
    LinkRequestIn,
    OneTapOut,
    OtpRequestOut,
    OtpVerifyIn,
    PreferencePageOut,
    PreferenceUpdateIn,
    Snooze,
    UnsubscribeAll,
    UpdateInfo,
)
from ahanroba_api.services import compliance
from ahanroba_api.services import contactability as cty
from ahanroba_api.services.core import (
    add_timeline,
    audit,
    emit_index,
    now,
    org_locale,
    retention_policy,
)
from ahanroba_common.crypto import contact_hash, hash_token
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.lexicon import canonical_city
from ahanroba_common.normalize import normalize_email, normalize_phone
from ahanroba_common.platform import CoreError, CoreUnavailable

CONSENT_TTL = timedelta(days=730)


@dataclass
class Resolved:
    token: PreferenceToken
    record: TalentRecord
    session: AsyncSession


@asynccontextmanager
async def resolve(services: Services, token: str) -> AsyncIterator[Resolved]:
    async with services.sessionmaker() as session, session.begin():
        await set_tenant(session, None)
        row = await session.scalar(
            select(PreferenceToken).where(PreferenceToken.token_hash == hash_token(token))
        )
        if row is None or row.expires_at < now():
            raise Problem(404, "token-invalid")
        tenant = row.tenant_id
        await session.execute(text("select set_config('app.rls_bypass', 'off', true)"))
        await set_tenant(session, tenant)
        record = await session.get(TalentRecord, row.talent_id)
        if record is None:
            raise Problem(404, "token-invalid")
        if record.merged_into:
            record = await session.get(TalentRecord, record.merged_into)
            if record is None:
                raise Problem(404, "token-invalid")
        row.used_at = now()
        yield Resolved(row, record, session)


async def _channel_states(
    session: AsyncSession, talent_id: str
) -> tuple[list[ChannelPreference], datetime | None]:
    points = (
        await session.scalars(select(ContactPoint).where(ContactPoint.talent_id == talent_id))
    ).all()
    prefs = (
        await session.scalars(
            select(ContactPreference)
            .where(ContactPreference.talent_id == talent_id)
            .order_by(ContactPreference.at)
        )
    ).all()
    latest: dict[str | None, ContactPreference] = {}
    for p in prefs:
        latest[p.channel] = p
    snoozed: datetime | None = None
    out: list[ChannelPreference] = []
    for channel, kind in (("email", ContactType.EMAIL), ("sms", ContactType.PHONE)):
        cp = next((c for c in points if c.type == kind), None)
        if cp is None:
            out.append(ChannelPreference(channel=channel, masked=None, state="unavailable"))
            continue
        pref = latest.get(channel) or latest.get(None)
        if pref is not None and latest.get(None) is not None and latest[None].at > pref.at:
            pref = latest[None]
        state = "subscribed"
        if pref is not None and pref.state == PreferenceState.OPTED_OUT:
            state = "unsubscribed"
        elif (
            pref is not None
            and pref.state == PreferenceState.SNOOZED
            and pref.until
            and pref.until > now()
        ):
            state = "snoozed"
            snoozed = pref.until
        out.append(ChannelPreference(channel=channel, masked=cp.masked, state=state))
    return out, snoozed


async def page(services: Services, token: str, lang: str) -> PreferencePageOut:
    async with resolve(services, token) as r:
        org = await org_name(services, r.record.tenant_id, lang)
        prov = (await primary_provenance(r.session, [r.record.id])).get(r.record.id)
        channels, snoozed = await _channel_states(r.session, r.record.id)
        campaign = (
            await r.session.get(Campaign, r.token.campaign_id) if r.token.campaign_id else None
        )
        consent = any(
            p.lawful_basis == LawfulBasis.EXPLICIT_CONSENT
            for p in (
                await r.session.scalars(
                    select(Provenance).where(Provenance.talent_id == r.record.id)
                )
            ).all()
        )
        audit(r.session, r.record.tenant_id, None, "preferences.viewed", r.record.id)
        return PreferencePageOut(
            org_name=org,
            provenance=provenance_for(prov, org, lang),
            channels=channels,
            snoozed_until=snoozed,
            re_permission_requested=bool(campaign and campaign.goal == CampaignGoal.RE_PERMISSION),
            consent_given=consent,
            locale=lang,
            campaign_name=campaign.name if campaign else None,
        )


async def update(
    services: Services, token: str, update: PreferenceUpdateIn, lang: str
) -> PreferencePageOut:
    body = update.root
    async with resolve(services, token) as r:
        tenant = r.record.tenant_id
        tid = r.record.id
        locale = await org_locale(r.session, tenant)
        if isinstance(body, UnsubscribeAll) or (
            isinstance(body, ChannelChange) and body.action == "unsubscribe"
        ):
            await replies_mod.opt_out(
                services,
                r.session,
                tenant,
                tid,
                body.channel if isinstance(body, ChannelChange) else None,
                PreferenceSource.PREFERENCE_PAGE,
            )
        elif isinstance(body, ChannelChange):
            r.session.add(
                ContactPreference(
                    id=new_id("cpf"),
                    tenant_id=tenant,
                    talent_id=tid,
                    channel=body.channel,
                    state=str(PreferenceState.OPTED_IN),
                    source=str(PreferenceSource.PREFERENCE_PAGE),
                )
            )
            await add_timeline(
                r.session,
                tenant,
                tid,
                TimelineKind.PREFERENCE,
                summary=texts.text("timeline.resubscribed", locale),
            )
        elif isinstance(body, Snooze):
            until = now() + timedelta(days=30 * body.months)
            await replies_mod.snooze(
                r.session, tenant, tid, until, PreferenceSource.PREFERENCE_PAGE
            )
            await stop_active_enrollments(services, r.session, tenant, [tid], "snoozed")
            await add_timeline(
                r.session,
                tenant,
                tid,
                TimelineKind.PREFERENCE,
                summary=texts.text("timeline.snoozed", locale, months=body.months),
            )
        elif isinstance(body, GiveConsent):
            policy = await retention_policy(r.session, tenant)
            r.session.add(
                Provenance(
                    id=new_id("prv"),
                    tenant_id=tenant,
                    talent_id=tid,
                    source_type=str(SourceType.MANUAL),
                    collected_at=now(),
                    lawful_basis=str(LawfulBasis.EXPLICIT_CONSENT),
                    notice_given=True,
                    evidence_ref=f"preference_page:{r.token.id}",
                    description=texts.text("provenance.preference_page", locale),
                    fields=["*"],
                    consent_valid_until=now() + CONSENT_TTL,
                )
            )
            r.record.primary_basis = str(LawfulBasis.EXPLICIT_CONSENT)
            await add_timeline(
                r.session,
                tenant,
                tid,
                TimelineKind.RE_PERMISSION,
                summary=texts.text("timeline.re_permission_granted", locale),
                retention=policy,
            )
        elif isinstance(body, UpdateInfo):
            if body.headline:
                r.record.headline = body.headline
            if body.city:
                r.record.location = canonical_city(body.city) or r.record.location
            r.record.field_provenance = {
                **(r.record.field_provenance or {}),
                "headline": "self",
                "location": "self",
            }
            r.record.bump()
            await add_timeline(
                r.session,
                tenant,
                tid,
                TimelineKind.UPDATED,
                summary=texts.text("timeline.updated_by_person", locale),
            )
            emit_index(r.session, tenant, [tid])
        await r.session.flush()
        await cty.recompute(r.session, tenant, [tid])
        audit(r.session, tenant, None, f"preferences.{body.action}", tid)
    return await page(services, token, lang)


async def one_click_unsubscribe(services: Services, token: str, lang: str = "en") -> AckOut:
    async with resolve(services, token) as r:
        await replies_mod.opt_out(
            services,
            r.session,
            r.record.tenant_id,
            r.record.id,
            r.token.channel,
            PreferenceSource.PREFERENCE_PAGE,
        )
        await r.session.flush()
        await cty.recompute(r.session, r.record.tenant_id, [r.record.id])
        audit(r.session, r.record.tenant_id, None, "preferences.one_click_unsubscribe", r.record.id)
    return AckOut(message=texts.text("preferences.unsubscribed", lang))


async def one_tap(services: Services, token: str, action: str, lang: str) -> OneTapOut:
    klass = ONE_TAP.get(action)
    if klass is None:
        raise Problem(422, "validation-error", detail="unknown action")
    async with resolve(services, token) as r:
        enrollment = (
            await r.session.get(Enrollment, r.token.enrollment_id)
            if r.token.enrollment_id
            else None
        )
        campaign = (
            await r.session.get(Campaign, r.token.campaign_id) if r.token.campaign_id else None
        )
        await replies_mod.apply(
            services,
            r.session,
            r.record.tenant_id,
            talent_id=r.record.id,
            enrollment=enrollment,
            campaign=campaign,
            channel=r.token.channel or "sms",
            c=Classification(klass, 1.0, source="one_tap"),
            body=None,
            core_message_id=None,
        )
        locale = campaign.locale if campaign else lang
    return OneTapOut(
        recorded=action, message=texts.text(f"preferences.{action}", locale), locale=locale
    )


async def request_otp(services: Services, token: str, kind: str, lang: str) -> OtpRequestOut:
    services.settings.require_sender()
    if kind == "export":
        services.storage.require_public()
    async with resolve(services, token) as r:
        cp = await r.session.scalar(
            select(ContactPoint).where(
                ContactPoint.talent_id == r.record.id, ContactPoint.type == ContactType.EMAIL
            )
        ) or await r.session.scalar(
            select(ContactPoint).where(
                ContactPoint.talent_id == r.record.id, ContactPoint.type == ContactType.PHONE
            )
        )
        if cp is None:
            raise Problem(409, "otp-failed", detail="No contact on file to verify you")
        destination = services.cipher.decrypt(r.record.tenant_id, cp.value_encrypted)
        try:
            otp_id = await services.platform.send_otp(
                destination,
                "email" if cp.type == ContactType.EMAIL else "sms",
                f"ahanroba_dsr_{kind}",
                hash_token(token),
                lang,
            )
        except (CoreError, CoreUnavailable) as exc:
            raise Problem(503, "core-unavailable") from exc
        await services.redis.set(f"otp:{otp_id}", r.token.token_hash, ex=600)
        return OtpRequestOut(otp_id=otp_id, sent_to=cp.masked, expires_in=600)


async def verify_otp(
    services: Services, token: str, body: OtpVerifyIn, lang: str
) -> DataRequestOut:
    if body.kind == "export":
        services.settings.require_sender()
        services.storage.require_public()
    bound = await services.redis.get(f"otp:{body.otp_id}")
    bound_str = bound.decode() if isinstance(bound, bytes) else bound
    if bound_str != hash_token(token):
        raise Problem(403, "otp-failed")
    try:
        ok = await services.platform.verify_otp(body.otp_id, body.code)
    except (CoreError, CoreUnavailable) as exc:
        raise Problem(503, "core-unavailable") from exc
    if not ok:
        raise Problem(403, "otp-failed")
    await services.redis.delete(f"otp:{body.otp_id}")
    async with resolve(services, token) as r:
        tenant = r.record.tenant_id
        task = await compliance.open_dsr(
            services,
            r.session,
            tenant,
            kind=DsrKind(body.kind),
            talent_ids=[r.record.id],
            source="preference_page",
        )
        result = await compliance.execute_dsr(services, r.session, tenant, task)
        if body.kind == "export" and result.get("url"):
            cp = await r.session.scalar(
                select(ContactPoint).where(
                    ContactPoint.talent_id == r.record.id, ContactPoint.type == ContactType.EMAIL
                )
            )
            if cp is not None:
                try:
                    await services.platform.send_message(
                        {
                            "channel": "email",
                            "to": {"email": services.cipher.decrypt(tenant, cp.value_encrypted)},
                            "subject": texts.text("preferences.export_subject", lang),
                            "body": texts.text("preferences.export_body", lang, url=result["url"]),
                            "kind": "dsr_export",
                        },
                        org_id=tenant,
                        key=f"dsr-export:{task.id}",
                    )
                except CoreError, CoreUnavailable:
                    pass
        return DataRequestOut(
            request_id=task.id, kind=task.kind, status=task.status, due_at=task.due_at
        )


async def link_request(services: Services, request: LinkRequestIn, lang: str = "en") -> AckOut:
    services.settings.require_sender()
    ack = AckOut(message=texts.text("preferences.link_requested", lang))
    body = request.root
    kind, value = (
        ("email", normalize_email(body.email))
        if isinstance(body, EmailLinkRequest)
        else ("phone", normalize_phone(body.phone))
    )
    if value is None:
        return ack
    digest = contact_hash(services.hash_key, kind, value)
    async with services.sessionmaker() as session, session.begin():
        await set_tenant(session, None)
        matches = (
            await session.execute(
                select(ContactPoint.tenant_id, ContactPoint.talent_id).where(
                    ContactPoint.type == kind, ContactPoint.value_hash == digest
                )
            )
        ).all()
        for tenant, talent_id in matches:
            token = await issue_token(
                session,
                tenant,
                talent_id,
                campaign_id=None,
                enrollment_id=None,
                channel="email" if kind == "email" else "sms",
                purpose="link_request",
            )
            links = link_set(services.settings.public_url, token, lang)
            org = await org_name(services, tenant, lang)
            try:
                await services.platform.send_message(
                    {
                        "channel": "email" if kind == "email" else "sms",
                        "to": {kind: value},
                        "subject": texts.text("preferences.link_subject", lang, org=org),
                        "body": texts.text(
                            "preferences.link_body", lang, url=links["preference_url"]
                        ),
                        "kind": "preference_link",
                    },
                    org_id=tenant,
                    key=f"link:{tenant}:{talent_id}:{now().date().isoformat()}",
                )
            except CoreError, CoreUnavailable:
                continue
    return ack

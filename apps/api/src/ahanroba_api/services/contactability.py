from collections import defaultdict
from collections.abc import Iterable
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.domain.contactability import (
    BasisFact,
    ContactabilityInput,
    PreferenceFact,
    Verdict,
    evaluate,
)
from ahanroba_api.domain.enums import (
    CHANNEL_CONTACT,
    Channel,
    LawfulBasis,
    PreferenceState,
    RecordStatus,
    SourceType,
)
from ahanroba_api.models import (
    Contactability,
    ContactPoint,
    ContactPreference,
    Enrollment,
    Provenance,
    TalentRecord,
)
from ahanroba_api.services.core import now, org_settings

UPSERT_CHUNK = 1000

CHANNELS = (Channel.EMAIL, Channel.SMS)


async def recompute(
    session: AsyncSession, tenant_id: str, talent_ids: Iterable[str]
) -> dict[str, dict[str, Verdict]]:
    ids = sorted(set(talent_ids))
    if not ids:
        return {}
    settings, _ = await org_settings(session, tenant_id)
    records = {
        r.id: r
        for r in (await session.scalars(select(TalentRecord).where(TalentRecord.id.in_(ids)))).all()
    }
    contacts: dict[str, list[ContactPoint]] = defaultdict(list)
    for cp in (
        await session.scalars(select(ContactPoint).where(ContactPoint.talent_id.in_(ids)))
    ).all():
        contacts[cp.talent_id].append(cp)
    provenance: dict[str, list[Provenance]] = defaultdict(list)
    for p in (
        await session.scalars(
            select(Provenance).where(
                Provenance.talent_id.in_(ids), Provenance.superseded_by.is_(None)
            )
        )
    ).all():
        provenance[p.talent_id].append(p)
    prefs: dict[str, list[ContactPreference]] = defaultdict(list)
    for pref in (
        await session.scalars(
            select(ContactPreference)
            .where(ContactPreference.talent_id.in_(ids))
            .order_by(ContactPreference.at)
        )
    ).all():
        prefs[pref.talent_id].append(pref)
    window = timedelta(days=settings.frequency_cap_days)
    last_campaign = dict(
        (
            await session.execute(
                select(Enrollment.talent_id, func.max(Enrollment.enrolled_at))
                .where(Enrollment.talent_id.in_(ids), Enrollment.state != "queued")
                .group_by(Enrollment.talent_id)
            )
        ).all()
    )
    current = now()
    out: dict[str, dict[str, Verdict]] = {}
    rows: list[dict[str, object]] = []
    for tid in ids:
        record = records.get(tid)
        if record is None:
            continue
        bases = tuple(
            BasisFact(
                basis=LawfulBasis(p.lawful_basis),
                collected_at=p.collected_at,
                network_only=p.source_type == SourceType.RESANA_NETWORK,
                consent_valid_until=p.consent_valid_until,
            )
            for p in provenance[tid]
        )
        pref_facts = tuple(
            PreferenceFact(
                Channel(p.channel) if p.channel else None,
                PreferenceState(p.state),
                p.until,
                p.at,
            )
            for p in prefs[tid]
        )
        verdicts: dict[str, Verdict] = {}
        for channel in CHANNELS:
            kind = CHANNEL_CONTACT[channel]
            points = [c for c in contacts[tid] if c.type == kind]
            verdict = evaluate(
                ContactabilityInput(
                    channel=channel,
                    status=RecordStatus(record.status),
                    has_contact=bool(points),
                    contact_bounced=bool(points) and all(c.bounced for c in points),
                    bases=bases,
                    last_interaction_at=record.last_interaction_at,
                    preferences=pref_facts,
                    last_campaign_at=last_campaign.get(tid),
                    frequency_window=window,
                ),
                current,
            )
            verdicts[str(channel)] = verdict
            rows.append(
                {
                    "tenant_id": tenant_id,
                    "talent_id": tid,
                    "channel": str(channel),
                    "state": str(verdict.state),
                    "reason": verdict.reason,
                    "computed_at": current,
                }
            )
        out[tid] = verdicts
    await session.flush()
    for start in range(0, len(rows), UPSERT_CHUNK):
        stmt = insert(Contactability).values(rows[start : start + UPSERT_CHUNK])
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Contactability.talent_id, Contactability.channel],
                set_={
                    "state": stmt.excluded.state,
                    "reason": stmt.excluded.reason,
                    "computed_at": stmt.excluded.computed_at,
                },
            )
        )
    return out


async def current_states(
    session: AsyncSession, talent_ids: Iterable[str]
) -> dict[str, dict[str, tuple[str, str]]]:
    ids = list(set(talent_ids))
    result: dict[str, dict[str, tuple[str, str]]] = defaultdict(dict)
    if not ids:
        return result
    for row in (
        await session.scalars(
            select(Contactability)
            .where(Contactability.talent_id.in_(ids))
            .execution_options(populate_existing=True)
        )
    ).all():
        result[row.talent_id][row.channel] = (row.state, row.reason)
    return result

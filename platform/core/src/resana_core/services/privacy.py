from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from resana_core.container import Services
from resana_core.i18n import normalize, t
from resana_core.models import DataRequest, NetworkProfile, User
from resana_core.outbox import emit
from resana_core.security import utcnow
from resana_core.services import system_mail
from resana_core.services.network import delete_profile, visible

DSR_DUE = timedelta(hours=72)
PRODUCTS = ("ahanroba",)


async def open_request(
    svc: Services,
    session: AsyncSession,
    *,
    kind: str,
    channel: str,
    value: str,
    user: User | None,
    locale: str,
) -> DataRequest:
    hashed = svc.hasher.email(value) if channel == "email" else svc.hasher.phone(value)
    hashes = [h for h in [hashed] if h]
    owner = user
    if owner is None and channel == "email":
        owner = await session.scalar(
            select(User).where(User.email == value, User.status == "active")
        )
    profile = (
        await session.scalar(select(NetworkProfile).where(NetworkProfile.user_id == owner.id))
        if owner
        else None
    )
    request = DataRequest(
        id=new_id("dsr"),
        kind=kind,
        user_id=owner.id if owner else None,
        contact_hashes=hashes,
        reply_to=svc.box.seal_json({"channel": channel, "value": value, "locale": locale}, "dsr"),
        status="open",
        results={},
        due_at=utcnow() + DSR_DUE,
    )
    session.add(request)
    core_result: dict[str, Any] = {
        "product": "core",
        "status": "completed",
        "matched": 1 if profile or owner else 0,
    }
    if profile is not None:
        if kind == "export":
            core_result["data"] = visible(profile) | {
                "visible_fields": profile.visible_fields,
                "discoverable": profile.discoverable,
            }
        else:
            await delete_profile(session, profile)
            core_result["deleted"] = 1
    request.results = {"core": [core_result]}
    emit(
        session,
        "core.dsr.requested",
        {
            "dsr_id": request.id,
            "kind": kind,
            "contact_hashes": hashes,
            "resana_user_id": owner.id if owner else None,
            "profile_id": profile.id if profile else None,
        },
        topic=Topics.CORE_DSR,
        org_id=None,
        subject=request.id,
    )
    await session.flush()
    return request


async def record_result(
    svc: Services, session: AsyncSession, dsr_id: str, body: dict[str, Any]
) -> DataRequest | None:
    request = await session.scalar(
        select(DataRequest).where(DataRequest.id == dsr_id).with_for_update()
    )
    if request is None:
        return None
    product = str(body.get("product") or "unknown")
    results = dict(request.results or {})
    results[product] = [*results.get(product, []), {k: v for k, v in body.items() if k != "url"}]
    request.results = results
    contact = svc.box.open_json(request.reply_to, "dsr")
    locale = normalize(contact.get("locale"))
    if contact.get("channel") == "email" and (
        body.get("url") or request.kind == "delete" or not body.get("matched")
    ):
        paragraphs = []
        if request.kind == "export" and body.get("url"):
            paragraphs = [t(locale, "mail.dsr.export"), str(body["url"])]
        elif request.kind == "delete" and body.get("matched"):
            paragraphs = [t(locale, "mail.dsr.delete")]
        elif not body.get("matched"):
            paragraphs = [t(locale, "mail.dsr.none")]
        if paragraphs:
            await system_mail.send(
                svc.mailer,
                svc.settings,
                to=str(contact["value"]),
                locale=locale,
                subject=t(locale, "mail.dsr.subject"),
                title=t(locale, "mail.dsr.subject"),
                paragraphs=paragraphs,
            )
    if all(p in results for p in PRODUCTS):
        request.status = "completed"
        request.completed_at = utcnow()
    return request

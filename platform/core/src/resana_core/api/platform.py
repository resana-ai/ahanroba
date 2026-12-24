from datetime import UTC, datetime
from typing import Annotated, Any

import structlog
from fastapi import APIRouter, File, Form, Request, UploadFile, status
from sqlalchemy import select

from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.jalali import from_jalali, to_jalali
from ahanroba_common.lexicon import Kind, canonical_skill, concepts_of
from ahanroba_common.queryparse import years_in
from resana_core.ai.embeddings import EmbeddingsUnavailable, similarity_matrix
from resana_core.ai.gateway import AiInvalidOutput, AiUnavailable, ConfigurationError, UnknownPrompt
from resana_core.api.deps import (
    CallerDep,
    IdemHeader,
    OrgHeader,
    ServiceCaller,
    idem_scope,
    org_access,
    remember,
    replay,
)
from resana_core.errors import ApiError
from resana_core.i18n import DEFAULT_LOCALE, normalize, t
from resana_core.models import (
    AgentRun,
    Approval,
    AuditEvent,
    Connection,
    Enrollment,
    HolidayOverride,
    LedgerEntry,
    Membership,
    Message,
    NetworkProfile,
    Notification,
    Org,
    Sequence,
    UsageRecord,
    User,
)
from resana_core.outbox import emit
from resana_core.security import utcnow
from resana_core.services import (
    billing,
    comms,
    documents,
    identity,
    network,
    otp,
    privacy,
    system_mail,
)
from resana_core.services.clamav import ScannerUnavailable
from resana_core.services.holidays import official_holidays
from resana_core.web.common import Db, Svc

log = structlog.get_logger()
router = APIRouter(prefix="/platform/v1", tags=["platform"])
MAX_UPLOAD = 25 * 1024 * 1024


@router.post("/authz/check")
async def authz_check(body: dict[str, Any], session: Db, _: ServiceCaller) -> dict[str, Any]:
    user = await session.get(User, str(body.get("user") or ""))
    if user is None or user.status != "active":
        return {"allowed": False, "role": None}
    role = await identity.role_in(session, user.id, str(body.get("org") or ""))
    if role is None and user.is_ops:
        return {"allowed": True, "role": "ops"}
    return {"allowed": role is not None, "role": role}


@router.get("/orgs/{org_id}")
async def get_org(org_id: str, session: Db, who: CallerDep) -> dict[str, Any]:
    await org_access(session, who, org_id)
    org = await session.get(Org, org_id)
    if org is None:
        raise ApiError(404, "not-found")
    return {
        "id": org.id,
        "name": org.name,
        "name_fa": org.name,
        "name_en": org.name_en or org.name,
        "plan": org.plan_id,
        "time_zone": org.time_zone,
        "status": org.status,
    }


@router.get("/orgs/{org_id}/members")
async def org_members(org_id: str, session: Db, who: CallerDep) -> dict[str, Any]:
    await org_access(session, who, org_id)
    rows = (
        await session.execute(
            select(User, Membership.role)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.org_id == org_id, User.status == "active")
            .order_by(Membership.created_at)
        )
    ).all()
    return {
        "items": [
            {
                "user_id": u.id,
                "name": u.name,
                "name_en": u.name_en or u.name,
                "email": u.email,
                "title": u.title,
                "role": r,
            }
            for u, r in rows
        ]
    }


@router.get("/users/{user_id}")
async def get_user(user_id: str, session: Db, _: ServiceCaller) -> dict[str, Any]:
    user = await session.get(User, user_id)
    if user is None or user.status != "active":
        raise ApiError(404, "not-found")
    return {
        "id": user.id,
        "name": user.name,
        "name_en": user.name_en or user.name,
        "title": user.title,
        "locale": user.locale,
    }


@router.get("/entitlements")
async def entitlements(
    org_id: str, session: Db, who: CallerDep, user_id: str | None = None
) -> dict[str, Any]:
    await org_access(session, who, org_id)
    org = await session.get(Org, org_id)
    if org is None:
        raise ApiError(404, "not-found")
    return {
        **await billing.entitlements(session, org),
        "usage": await billing.usage(session, org_id),
    }


@router.post("/usage", status_code=status.HTTP_202_ACCEPTED)
async def report_usage(
    body: dict[str, Any], session: Db, who: ServiceCaller, key: IdemHeader = None
) -> dict[str, Any]:
    if key and await session.scalar(
        select(UsageRecord.id).where(UsageRecord.idempotency_key == f"{who.client_id}:{key}")
    ):
        return {"accepted": True, "replayed": True}
    quantity = int(body.get("quantity") or 0)
    if quantity < 0 or not body.get("unit") or not body.get("org_id"):
        raise ApiError(422, "validation-error")
    session.add(
        UsageRecord(
            id=new_id("use"),
            org_id=str(body["org_id"]),
            product=who.product,
            unit=str(body["unit"]),
            quantity=quantity,
            idempotency_key=f"{who.client_id}:{key}" if key else None,
        )
    )
    return {"accepted": True}


@router.post("/audit", status_code=status.HTTP_202_ACCEPTED)
async def audit(
    body: dict[str, Any], session: Db, who: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    events = list(body.get("events") or [])
    for e in events[:500]:
        session.add(
            AuditEvent(
                id=new_id("aud"),
                org_id=str(e.get("org_id") or org or "") or None,
                product=who.product,
                actor_id=e.get("actor_id"),
                action=str(e.get("action") or "unknown")[:120],
                target=str(e.get("target") or "")[:200] or None,
                meta=dict(e.get("meta") or {}),
            )
        )
    return {"accepted": len(events[:500])}


@router.post("/otp")
async def send_otp(body: dict[str, Any], session: Db, svc: Svc, _: ServiceCaller) -> dict[str, Any]:
    try:
        row = await otp.issue(
            svc,
            session,
            destination=str(body.get("destination") or ""),
            channel=body.get("channel"),
            purpose=str(body.get("purpose") or "generic")[:40],
            bound_hash=body.get("bound_hash"),
            locale=normalize(body.get("locale")),
        )
    except otp.OtpError as exc:
        statuses = {"invalid-destination": 422, "rate-limited": 429, "delivery-failed": 503}
        raise ApiError(statuses.get(exc.code, 422), exc.code) from exc
    kind, value = otp.destination_of(str(body.get("destination") or ""))
    return {
        "otp_id": row.id,
        "expires_in": int(otp.OTP_TTL.total_seconds()),
        "sent_to": otp.masked(kind, value),
    }


@router.post("/otp/{otp_id}/verify")
async def verify_otp(
    otp_id: str, body: dict[str, Any], session: Db, _: ServiceCaller
) -> dict[str, Any]:
    ok, row = await otp.verify(session, otp_id, str(body.get("code") or ""))
    if row is None:
        raise ApiError(404, "not-found")
    if not ok and row.attempts >= otp.MAX_ATTEMPTS:
        return {"verified": False, "reason": "too_many_attempts"}
    return {"verified": ok}


@router.post("/dsr/{dsr_id}/result", status_code=status.HTTP_202_ACCEPTED)
async def dsr_result(
    dsr_id: str, body: dict[str, Any], session: Db, svc: Svc, who: ServiceCaller
) -> dict[str, Any]:
    request = await privacy.record_result(
        svc, session, dsr_id, {**body, "product": body.get("product") or who.product}
    )
    if request is None:
        raise ApiError(404, "not-found")
    return {"accepted": True, "status": request.status}


@router.post("/messages")
async def send_message(
    request: Request,
    body: dict[str, Any],
    session: Db,
    svc: Svc,
    who: ServiceCaller,
    org: OrgHeader = None,
    key: IdemHeader = None,
) -> dict[str, Any]:
    scope = idem_scope(request, who, key)
    if (prior := await replay(session, scope)) is not None:
        return prior
    org_id = str(body.get("org_id") or org or "") or None
    if body.get("channel") == "resana_chat":
        if org_id is None:
            raise ApiError(400, "org-required")
        profile_id = str((body.get("to") or {}).get("profile_id") or "")
        try:
            message, conversation = await network.contact_request(
                session,
                svc.settings,
                svc.mailer,
                svc.box,
                org_id=org_id,
                profile_id=profile_id,
                body=str(body.get("body") or ""),
                ref=body.get("ref"),
            )
        except network.NetworkError as exc:
            raise ApiError(404 if exc.code == "not-found" else 409, exc.code) from exc
        return remember(
            session,
            scope,
            {
                "message_id": message.id,
                "status": message.status,
                "conversation_ref": conversation.id,
            },
        )
    try:
        message = await comms.create_message(
            svc, session, org_id=org_id, product=who.product, payload=body
        )
    except comms.CommsError as exc:
        raise ApiError(422, exc.code) from exc
    return remember(
        session,
        scope,
        {"message_id": message.id, "status": message.status, "conversation_ref": None},
    )


@router.get("/messages/{message_id}")
async def get_message(
    message_id: str, session: Db, who: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    message = await session.get(Message, message_id)
    if message is None or (org and message.org_id and message.org_id != org):
        raise ApiError(404, "not-found")
    return {
        "id": message.id,
        "org_id": message.org_id,
        "direction": message.direction,
        "channel": message.channel,
        "kind": message.kind,
        "ref": message.ref,
        "status": message.status,
        "error": message.error,
        "subject": message.subject,
        "text": message.body if message.direction == "inbound" else None,
        "body": message.body,
        "sequence_id": message.sequence_id,
        "enrollment_id": message.enrollment_id,
        "enrollment_ref": message.enrollment_ref,
        "step": message.step,
        "reply_to_message_id": message.reply_to_message_id,
        "created_at": message.created_at.isoformat(),
        "sent_at": message.sent_at.isoformat() if message.sent_at else None,
    }


@router.post("/sequences")
async def create_sequence(
    request: Request,
    body: dict[str, Any],
    session: Db,
    svc: Svc,
    who: ServiceCaller,
    org: OrgHeader = None,
    key: IdemHeader = None,
) -> dict[str, Any]:
    scope = idem_scope(request, who, key)
    if (prior := await replay(session, scope)) is not None:
        return prior
    org_id = str(body.get("org_id") or org or "")
    if not org_id:
        raise ApiError(400, "org-required")
    try:
        seq = await comms.create_sequence(
            session, svc.box, org_id=org_id, product=who.product, payload=body
        )
    except comms.CommsError as exc:
        raise ApiError(422, exc.code) from exc
    rows = (await session.scalars(select(Enrollment).where(Enrollment.sequence_id == seq.id))).all()
    return remember(
        session,
        scope,
        {
            "sequence_id": seq.id,
            "status": seq.status,
            "enrollments": [{"ref": e.ref, "enrollment_id": e.id} for e in rows],
        },
    )


async def _sequence(session: Db, sequence_id: str, org: str | None) -> Sequence:
    seq = await session.get(Sequence, sequence_id)
    if seq is None or (org and seq.org_id != org):
        raise ApiError(404, "not-found")
    return seq


@router.get("/sequences/{sequence_id}")
async def get_sequence(
    sequence_id: str, session: Db, _: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    seq = await _sequence(session, sequence_id, org)
    rows = (await session.scalars(select(Enrollment).where(Enrollment.sequence_id == seq.id))).all()
    return {
        "id": seq.id,
        "org_id": seq.org_id,
        "ref": seq.ref,
        "status": seq.status,
        "steps": seq.steps,
        "send_window": seq.send_window,
        "enrollments": [
            {
                "id": e.id,
                "ref": e.ref,
                "status": e.status,
                "next_step": e.next_step,
                "due_at": e.due_at.isoformat(),
                "stopped_reason": e.stopped_reason,
            }
            for e in rows
        ],
    }


@router.patch("/sequences/{sequence_id}")
async def patch_sequence(
    sequence_id: str, body: dict[str, Any], session: Db, _: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    seq = await _sequence(session, sequence_id, org)
    new_status = body.get("status")
    if new_status not in {"active", "paused", "cancelled"}:
        raise ApiError(422, "validation-error")
    if seq.status in {"cancelled", "completed"} and new_status != seq.status:
        raise ApiError(409, "invalid-state")
    seq.status = str(new_status)
    if new_status == "cancelled":
        for e in (
            await session.scalars(
                select(Enrollment).where(
                    Enrollment.sequence_id == seq.id, Enrollment.status == "active"
                )
            )
        ).all():
            e.status = "stopped"
            e.stopped_reason = "cancelled"
    return {"sequence_id": seq.id, "status": seq.status}


async def _enrollment(
    session: Db, sequence_id: str, enrollment_id: str, org: str | None
) -> Enrollment:
    await _sequence(session, sequence_id, org)
    enr = await session.get(Enrollment, enrollment_id)
    if enr is None or enr.sequence_id != sequence_id:
        raise ApiError(404, "not-found")
    return enr


@router.post("/sequences/{sequence_id}/enrollments/{enrollment_id}/stop")
async def stop_enrollment(
    sequence_id: str,
    enrollment_id: str,
    body: dict[str, Any],
    session: Db,
    _: ServiceCaller,
    org: OrgHeader = None,
) -> dict[str, Any]:
    enr = await _enrollment(session, sequence_id, enrollment_id, org)
    if enr.status in {"active", "replied"}:
        enr.status = "stopped"
        enr.stopped_reason = str(body.get("reason") or "stopped")[:80]
    return {"enrollment_id": enr.id, "status": enr.status}


@router.post("/sequences/{sequence_id}/enrollments/{enrollment_id}/resume")
async def resume_enrollment(
    sequence_id: str,
    enrollment_id: str,
    body: dict[str, Any],
    session: Db,
    _: ServiceCaller,
    org: OrgHeader = None,
) -> dict[str, Any]:
    enr = await _enrollment(session, sequence_id, enrollment_id, org)
    if enr.status in {"replied", "active"}:
        enr.status = "active"
        if body.get("not_before"):
            parsed = datetime.fromisoformat(str(body["not_before"]))
            enr.due_at = parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    return {"enrollment_id": enr.id, "status": enr.status, "due_at": enr.due_at.isoformat()}


@router.post("/notifications", status_code=status.HTTP_202_ACCEPTED)
async def notifications(
    body: dict[str, Any], session: Db, svc: Svc, who: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    user_ids = list(body.get("user_ids") or ([body["user_id"]] if body.get("user_id") else []))
    channels = set(body.get("channels") or ["in_app"])
    sent = 0
    for uid in dict.fromkeys(user_ids):
        user = await session.get(User, str(uid))
        if user is None or user.status != "active":
            continue
        row = Notification(
            id=new_id("ntf"),
            org_id=str(body.get("org_id") or org or "") or None,
            user_id=user.id,
            product=who.product,
            kind=str(body.get("kind") or "info")[:80],
            title=str(body.get("title") or "")[:300],
            body=body.get("body"),
            link=body.get("link"),
        )
        session.add(row)
        if "email" in channels:
            link = body.get("link")
            action = (
                (svc_label(user.locale), absolute(svc.settings.product_url, link)) if link else None
            )
            if await system_mail.send(
                svc.mailer,
                svc.settings,
                to=user.email,
                locale=user.locale,
                subject=row.title,
                title=row.title,
                paragraphs=[str(row.body or "")] if row.body else [],
                action=action,
            ):
                row.emailed_at = utcnow()
        sent += 1
    return {"accepted": sent}


def svc_label(locale: str) -> str:
    return t(locale, "mail.notification.open")


def absolute(base: str | None, link: str) -> str:
    if link.startswith(("http://", "https://")) or not base:
        return link
    return f"{base.rstrip('/')}/{link.lstrip('/')}"


@router.post("/suppressions", status_code=status.HTTP_201_CREATED)
async def suppress(body: dict[str, Any], session: Db, _: ServiceCaller) -> dict[str, Any]:
    if not body.get("org_id") or not body.get("contact_hash"):
        raise ApiError(422, "validation-error")
    channels = await comms.suppress(
        session,
        str(body["org_id"]),
        body.get("channel"),
        str(body["contact_hash"]),
        str(body.get("reason") or "requested"),
    )
    return {"suppressed": channels}


@router.get("/connections")
async def connections(
    session: Db, who: CallerDep, kind: str = "mailbox", org: OrgHeader = None
) -> dict[str, Any]:
    org_id = await org_access(session, who, org)
    rows = (
        await session.scalars(
            select(Connection).where(Connection.org_id == org_id, Connection.kind == kind)
        )
    ).all()
    return {
        "items": [
            {
                "id": c.id,
                "org_id": c.org_id,
                "kind": c.kind,
                "provider": c.provider,
                "address": c.address,
                "display_name": c.display_name,
                "owner_id": c.owner_id,
                "status": c.status,
            }
            for c in rows
        ]
    }


@router.post("/files/scan")
async def scan(svc: Svc, _: ServiceCaller, file: Annotated[UploadFile, File()]) -> dict[str, Any]:
    content = await file.read(MAX_UPLOAD + 1)
    if len(content) > MAX_UPLOAD:
        return {"verdict": "too_large", "engine": "clamav"}
    try:
        verdict, signature = await svc.clamav.scan(content)
    except ScannerUnavailable as exc:
        raise ApiError(503, "scanner-unavailable") from exc
    return {"verdict": verdict, "signature": signature, "engine": "clamav"}


@router.post("/ai/chat/completions")
async def chat(
    body: dict[str, Any], svc: Svc, who: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    try:
        return await svc.ai.chat_response(
            str(body.get("prompt_id") or ""),
            dict(body.get("variables") or {}),
            locale=normalize(body.get("locale")),
            org_id=org,
            caller=who.client_id,
        )
    except UnknownPrompt as exc:
        raise ApiError(404, "unknown-prompt", str(exc)) from exc
    except (AiUnavailable, ConfigurationError) as exc:
        raise ApiError(503, "ai-unavailable", str(exc)[:200]) from exc
    except AiInvalidOutput as exc:
        raise ApiError(502, "ai-invalid-output", str(exc)[:300]) from exc


@router.post("/ai/embeddings")
async def embeddings(body: dict[str, Any], svc: Svc, _: ServiceCaller) -> dict[str, Any]:
    texts = body.get("input") or []
    if isinstance(texts, str):
        texts = [texts]
    if len(texts) > 256:
        raise ApiError(422, "validation-error", "at most 256 inputs")
    try:
        vectors = await svc.embedder.embed([str(t) for t in texts])
    except EmbeddingsUnavailable as exc:
        raise ApiError(503, "ai-unavailable") from exc
    return {
        "model": svc.embedder.model_name,
        "dimensions": svc.embedder.dim,
        "data": [{"index": i, "embedding": v} for i, v in enumerate(vectors)],
        "usage": {"total_tokens": sum(len(str(t)) // 4 + 1 for t in texts)},
    }


@router.post("/ai/rerank")
async def rerank(body: dict[str, Any], svc: Svc, _: ServiceCaller) -> dict[str, Any]:
    docs = [str(d) for d in body.get("documents") or []]
    query = str(body.get("query") or "")
    if not docs:
        return {"results": []}
    try:
        vectors = await svc.embedder.embed([query, *docs])
    except EmbeddingsUnavailable as exc:
        raise ApiError(503, "ai-unavailable") from exc
    sims = similarity_matrix([vectors[0]], vectors[1:])[0]
    ranked = sorted(((i, round(float(s), 4)) for i, s in enumerate(sims)), key=lambda x: -x[1])
    top_n = body.get("top_n")
    if top_n:
        ranked = ranked[: int(top_n)]
    return {
        "model": svc.embedder.model_name,
        "results": [{"index": i, "relevance_score": s} for i, s in ranked],
    }


@router.post("/documents/parse")
async def parse_document(
    svc: Svc,
    who: ServiceCaller,
    file: Annotated[UploadFile, File()],
    retain: Annotated[str, Form()] = "false",
    org: OrgHeader = None,
) -> dict[str, Any]:
    content = await file.read(MAX_UPLOAD + 1)
    job = new_id("prs")
    if len(content) > MAX_UPLOAD:
        return {"parse_job_id": job, "status": "failed", "error": "too_large"}
    name = file.filename or "document"
    try:
        text, method = await documents.extract_text(name, content)
    except documents.ParseError as exc:
        return {"parse_job_id": job, "status": "failed", "error": exc.code}
    if not text.strip():
        return {"parse_job_id": job, "status": "failed", "error": "empty"}
    today = datetime.now(UTC).date()
    fields = documents.rule_fields(text, today)
    model = "rules"
    if svc.ai.available:
        try:
            content_ai, meta, _ = await svc.ai.complete(
                "prompts/core/cv_parser",
                {"text": text[:24000]},
                locale=DEFAULT_LOCALE,
                org_id=org,
                caller=who.client_id,
            )
            jalali = content_ai.get("resume_date_jalali")
            if jalali and not content_ai.get("resume_date"):
                jy, jm, jd = (int(x) for x in str(jalali).split("/"))
                content_ai["resume_date"] = from_jalali(jy, jm, jd).isoformat()
            content_ai["skills"] = sorted(
                {canonical_skill(s) for s in content_ai.get("skills") or []}
            )
            fields = documents.merge_ai_fields(fields, content_ai)
            model = str(meta["model"])
        except AiUnavailable, AiInvalidOutput, ConfigurationError, ValueError:
            log.info("cv_parser_fallback", job=job)
    return {
        "parse_job_id": job,
        "status": "completed",
        "text": text,
        "fields": fields,
        "method": method,
        "model": model,
        "retained": retain == "true",
    }


@router.post("/skills/normalize")
async def normalize_skills(body: dict[str, Any], _: ServiceCaller) -> dict[str, Any]:
    items = []
    for raw in body.get("skills") or []:
        key = canonical_skill(str(raw))
        concept = next((c for c in concepts_of(str(raw), Kind.SKILL) if c.key == key), None)
        items.append(
            {
                "input": raw,
                "key": key,
                "label_fa": concept.fa if concept else raw,
                "label_en": concept.en if concept else raw,
                "known": concept is not None,
            }
        )
    return {"items": items}


def _facts(candidate: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if candidate.get("headline"):
        out.append(("headline", str(candidate["headline"])))
    out.extend(("skills", str(s)) for s in candidate.get("skills") or [])
    out.extend(("industries", str(s)) for s in candidate.get("industries") or [])
    for exp in candidate.get("experiences") or []:
        text = " — ".join(str(exp.get(k)) for k in ("title", "company") if exp.get(k))
        if text:
            out.append(("experiences", text))
    if candidate.get("summary"):
        out.append(("summary", str(candidate["summary"])[:500]))
    if candidate.get("city"):
        out.append(("city", str(candidate["city"])))
    return out


@router.post("/match/score")
async def match_score(body: dict[str, Any], svc: Svc, _: ServiceCaller) -> dict[str, Any]:
    req = body.get("requirements") or {}
    candidate = body.get("candidate") or {}
    must = [str(x) for x in req.get("must_have") or []]
    nice = [str(x) for x in req.get("nice_to_have") or []]
    facts = _facts(candidate)
    skills = {canonical_skill(str(s)) for s in candidate.get("skills") or []}
    years = candidate.get("experience_years")
    requirements = must + nice
    evidence: dict[str, dict[str, Any]] = {}
    pending: list[str] = []
    for r in requirements:
        need = years_in(r)
        if need is not None:
            if isinstance(years, int) and years >= need:
                evidence[r] = {
                    "requirement": r,
                    "field": "experience_years",
                    "value": str(years),
                    "similarity": 1.0,
                }
            continue
        hit = next((c for c in concepts_of(r, Kind.SKILL) if c.key in skills), None)
        if hit is not None:
            evidence[r] = {"requirement": r, "field": "skills", "value": hit.en, "similarity": 1.0}
            continue
        pending.append(r)
    if pending and facts:
        try:
            vectors = await svc.embedder.embed([*pending, *(text for _, text in facts)])
            sims = similarity_matrix(vectors[: len(pending)], vectors[len(pending) :])
            for i, r in enumerate(pending):
                j = int(sims[i].argmax())
                best = float(sims[i][j])
                if best >= 0.62:
                    field, value = facts[j]
                    evidence[r] = {
                        "requirement": r,
                        "field": field,
                        "value": value,
                        "similarity": round(best, 3),
                    }
        except EmbeddingsUnavailable:
            log.warning("match_embeddings_unavailable")
    matched_must = sum(1 for r in must if r in evidence)
    matched_nice = sum(1 for r in nice if r in evidence)
    score = 0.7 * (matched_must / len(must) if must else 1.0) + 0.3 * (
        matched_nice / len(nice) if nice else 0.5
    )
    return {
        "score": round(score, 4),
        "evidence": [evidence[r] for r in requirements if r in evidence],
        "missing": [r for r in must if r not in evidence],
        "model": f"embeddings:{svc.embedder.model_name}",
    }


@router.get("/search/talent")
async def search_talent(
    session: Db,
    svc: Svc,
    who: ServiceCaller,
    q: str = "",
    skills: str = "",
    roles: str = "",
    city: str = "",
    remote_ok: bool | None = None,
    min_years: int | None = None,
    limit: int = 20,
    cursor: str | None = None,
) -> dict[str, Any]:
    return await network.search(
        session,
        svc.embedder,
        q=q,
        skills=[s for s in skills.split(",") if s.strip()],
        roles=[r for r in roles.split(",") if r.strip()],
        cities=[c for c in city.split(",") if c.strip()],
        remote_ok=remote_ok,
        min_years=min_years,
        limit=max(1, min(limit, 50)),
        offset=int(cursor) if cursor and cursor.isdigit() else 0,
    )


@router.get("/profiles/{profile_id}")
async def get_profile(
    profile_id: str, session: Db, _: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    row = (
        await session.execute(
            select(NetworkProfile, User)
            .join(User, User.id == NetworkProfile.user_id)
            .where(NetworkProfile.id == profile_id)
        )
    ).first()
    if row is None:
        raise ApiError(404, "not-found")
    profile, user = row
    granted = await network.is_granted(session, org, profile.id)
    if (not profile.discoverable and not granted) or user.status != "active":
        raise ApiError(404, "not-found")
    return network.visible(profile, user, granted) | {
        "visibility_version": profile.visibility_version,
        "granted": granted,
    }


def _approval_out(a: Approval, who: Any) -> dict[str, Any]:
    return {
        "approval_id": a.id,
        "org_id": a.org_id,
        "product": a.product,
        "kind": a.kind,
        "subject_ref": a.subject_ref,
        "title": a.title,
        "summary": a.summary,
        "payload": a.payload,
        "approver_ids": a.approver_ids,
        "requested_by": a.requested_by,
        "action_class": a.action_class,
        "status": a.status,
        "decided_by": a.decided_by,
        "note": a.note,
        "created_at": a.created_at.isoformat(),
        "decided_at": a.decided_at.isoformat() if a.decided_at else None,
    }


@router.post("/approvals")
async def create_approval(
    request: Request,
    body: dict[str, Any],
    session: Db,
    who: ServiceCaller,
    org: OrgHeader = None,
    key: IdemHeader = None,
) -> dict[str, Any]:
    scope = idem_scope(request, who, key)
    if (prior := await replay(session, scope)) is not None:
        return prior
    org_id = str(body.get("org_id") or org or "")
    if not org_id:
        raise ApiError(400, "org-required")
    approval = Approval(
        id=new_id("apr"),
        org_id=org_id,
        product=str(body.get("product") or who.product),
        kind=str(body.get("kind") or "generic"),
        subject_ref=body.get("subject_ref"),
        title=body.get("title"),
        summary=body.get("summary"),
        payload=dict(body.get("payload") or {}),
        approver_ids=[str(x) for x in body.get("approver_ids") or []],
        requested_by=body.get("requested_by"),
        action_class=str(body.get("action_class") or "outward"),
        status="pending",
    )
    session.add(approval)
    return remember(session, scope, {"approval_id": approval.id, "status": "pending"})


@router.get("/approvals")
async def list_approvals(
    session: Db,
    who: CallerDep,
    status: str | None = None,
    product: str | None = None,
    org: OrgHeader = None,
) -> dict[str, Any]:
    org_id = await org_access(session, who, org)
    stmt = select(Approval).where(Approval.org_id == org_id)
    if status:
        stmt = stmt.where(Approval.status == status)
    if product:
        stmt = stmt.where(Approval.product == product)
    rows = (await session.scalars(stmt.order_by(Approval.created_at.desc()).limit(200))).all()
    return {"items": [_approval_out(a, who) for a in rows]}


@router.post("/approvals/{approval_id}/decision")
async def decide_approval(
    approval_id: str, body: dict[str, Any], session: Db, who: CallerDep
) -> dict[str, Any]:
    if who.is_service:
        raise ApiError(403, "forbidden", "approvals are decided by people")
    approval = await session.scalar(
        select(Approval).where(Approval.id == approval_id).with_for_update()
    )
    if approval is None:
        raise ApiError(404, "not-found")
    role = await identity.role_in(session, who.sub, approval.org_id)
    if role is None:
        raise ApiError(404, "not-found")
    if (
        approval.approver_ids
        and who.sub not in approval.approver_ids
        and role not in {"owner", "admin"}
    ):
        raise ApiError(403, "forbidden", "not an approver for this request")
    if not approval.approver_ids and role not in {"owner", "admin"}:
        raise ApiError(403, "forbidden", "only admins can decide this request")
    if approval.status != "pending":
        raise ApiError(409, "invalid-state", "already decided")
    decision = body.get("decision")
    if decision not in {"approved", "rejected", "changes_requested"}:
        raise ApiError(422, "validation-error")
    approval.status = str(decision)
    approval.decided_by = who.sub
    approval.note = body.get("note")
    approval.decided_at = utcnow()
    emit(
        session,
        "core.approval.decided",
        {
            "approval_id": approval.id,
            "subject_ref": approval.subject_ref,
            "kind": approval.kind,
            "decision": decision,
            "decided_by": who.sub,
            "note": approval.note,
            "org_id": approval.org_id,
            "product": approval.product,
        },
        topic=Topics.CORE_APPROVAL,
        org_id=approval.org_id,
        subject=approval.id,
    )
    return _approval_out(approval, who)


@router.post("/agents/runs")
async def start_run(
    body: dict[str, Any], session: Db, who: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    if not org:
        raise ApiError(400, "org-required")
    run = AgentRun(
        id=new_id("run"),
        org_id=org,
        product=str(body.get("product") or who.product),
        kind=str(body.get("kind") or "agent"),
        subject_ref=body.get("subject_ref"),
        requested_by=body.get("requested_by"),
        status="running",
    )
    session.add(run)
    return {"run_id": run.id, "status": run.status}


@router.patch("/agents/runs/{run_id}")
async def finish_run(
    run_id: str, body: dict[str, Any], session: Db, _: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    run = await session.get(AgentRun, run_id)
    if run is None or (org and run.org_id != org):
        raise ApiError(404, "not-found")
    run.status = str(body.get("status") or run.status)[:20]
    if run.status in {"completed", "failed", "cancelled"}:
        run.finished_at = utcnow()
    return {"run_id": run.id, "status": run.status}


@router.post("/agents/ledger", status_code=status.HTTP_202_ACCEPTED)
async def agent_ledger(
    body: dict[str, Any], session: Db, _: ServiceCaller, org: OrgHeader = None
) -> dict[str, Any]:
    entries = list(body.get("entries") or [])
    for entry in entries[:1000]:
        session.add(
            LedgerEntry(
                id=new_id("led"),
                org_id=str(entry.get("org_id") or org or ""),
                run_id=entry.get("run_ref") or entry.get("run_id"),
                entry=dict(entry),
            )
        )
    return {"accepted": len(entries[:1000])}


@router.get("/reference/holidays")
async def holidays(session: Db, _: CallerDep, year: int | None = None) -> dict[str, Any]:
    jy = year or to_jalali(datetime.now(UTC).date())[0]
    items: list[dict[str, Any]] = [
        {
            "date": h.day.isoformat(),
            "kind": "official",
            "key": h.key,
            "title_fa": h.title_fa,
            "title_en": h.title_en,
            "calendar": h.calendar,
        }
        for h in official_holidays(jy)
    ]
    start, end = from_jalali(jy, 1, 1), from_jalali(jy + 1, 1, 1)
    overrides = (
        await session.scalars(
            select(HolidayOverride).where(HolidayOverride.day >= start, HolidayOverride.day < end)
        )
    ).all()
    removed = {o.day.isoformat() for o in overrides if o.action == "remove"}
    items = [i for i in items if i["date"] not in removed]
    items += [
        {
            "date": o.day.isoformat(),
            "kind": "override",
            "key": "override",
            "title_fa": o.title,
            "title_en": o.title,
            "calendar": "solar",
        }
        for o in overrides
        if o.action == "add"
    ]
    return {
        "calendar": "jalali",
        "year": jy,
        "version": f"{jy}.{len(overrides)}",
        "items": sorted(items, key=lambda i: str(i["date"])),
    }

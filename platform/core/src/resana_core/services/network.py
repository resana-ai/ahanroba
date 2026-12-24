from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_common.events import Topics
from ahanroba_common.ids import new_id
from ahanroba_common.lexicon import Kind, canonical_city, canonical_skill, concepts_of, label
from ahanroba_common.normalize import fold
from resana_core.ai.embeddings import EmbeddingsUnavailable, LocalEmbedder, similarity_matrix
from resana_core.i18n import t
from resana_core.models import ContactGrant, Conversation, Message, NetworkProfile, Org, User
from resana_core.outbox import emit
from resana_core.security import SecretBox, utcnow
from resana_core.services import system_mail
from resana_core.services.mailer import Mailer
from resana_core.settings import Settings

log = structlog.get_logger()
VISIBLE_OPTIONS = ("headline", "city", "experience_years", "skills", "industries", "summary")
FIELD_LABELS = {
    "headline": "headline",
    "city": "city",
    "experience_years": "years",
    "skills": "skills",
    "industries": "industries",
    "summary": "summary",
}
REQUEST_TTL = timedelta(days=14)
MAX_CANDIDATES = 5000


class NetworkError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class ProfileInput:
    headline: str
    city: str | None
    remote_ok: bool
    experience_years: int | None
    skills: list[str]
    industries: list[str]
    summary: str | None
    visible_fields: list[str]
    discoverable: bool


def profile_text(p: NetworkProfile) -> str:
    parts = [
        p.headline or "",
        p.city or "",
        " ".join(p.skills or []),
        " ".join(p.industries or []),
        p.summary or "",
    ]
    if p.experience_years is not None:
        parts.append(f"{p.experience_years} years experience")
    return " | ".join(x for x in parts if x)


def _canon_list(values: list[str]) -> set[str]:
    return {canonical_skill(v) for v in values if v.strip()}


async def upsert_profile(
    session: AsyncSession, embedder: LocalEmbedder, user: User, data: ProfileInput
) -> NetworkProfile:
    profile = await session.scalar(select(NetworkProfile).where(NetworkProfile.user_id == user.id))
    created = profile is None
    if profile is None:
        profile = NetworkProfile(
            id=new_id("prf"),
            user_id=user.id,
            visibility_version=1,
            skills=[],
            industries=[],
            visible_fields=[],
        )
        session.add(profile)
    was = (profile.discoverable, tuple(profile.visible_fields or []))
    profile.headline = data.headline.strip()[:200] or None
    profile.city = (data.city or "").strip()[:120] or None
    profile.remote_ok = data.remote_ok
    profile.experience_years = data.experience_years
    profile.skills = list(dict.fromkeys(s.strip() for s in data.skills if s.strip()))[:60]
    profile.industries = list(dict.fromkeys(s.strip() for s in data.industries if s.strip()))[:20]
    profile.summary = (data.summary or "").strip()[:1200] or None
    profile.visible_fields = [f for f in VISIBLE_OPTIONS if f in data.visible_fields]
    profile.discoverable = data.discoverable
    try:
        profile.embedding = (await embedder.embed([profile_text(profile)]))[0]
    except EmbeddingsUnavailable:
        log.warning("profile_embedding_failed", profile_id=profile.id)
        profile.embedding = None
    now = (profile.discoverable, tuple(profile.visible_fields))
    if created or now != was:
        profile.visibility_version = (profile.visibility_version or 0) + (0 if created else 1)
        emit(
            session,
            "core.profile.visibility_changed",
            {
                "profile_id": profile.id,
                "visibility": "discoverable" if profile.discoverable else "hidden",
                "visible_fields": profile.visible_fields,
                "visibility_version": profile.visibility_version,
            },
            topic=Topics.CORE_PROFILE,
            org_id=None,
            subject=profile.id,
        )
    await session.flush()
    return profile


async def delete_profile(session: AsyncSession, profile: NetworkProfile) -> None:
    grants = (
        await session.scalars(
            select(ContactGrant).where(
                ContactGrant.profile_id == profile.id, ContactGrant.revoked_at.is_(None)
            )
        )
    ).all()
    for grant in grants:
        emit(
            session,
            "core.consent.revoked",
            {
                "purpose": "contact_request",
                "profile_id": profile.id,
                "org_id": grant.org_id,
                "grant_id": grant.id,
            },
            topic=Topics.CORE_CONSENT,
            org_id=grant.org_id,
            subject=grant.id,
        )
    emit(
        session,
        "core.profile.deleted",
        {"profile_id": profile.id},
        topic=Topics.CORE_PROFILE,
        org_id=None,
        subject=profile.id,
    )
    await session.delete(profile)


def visible(
    profile: NetworkProfile, user: User | None = None, granted: bool = False
) -> dict[str, Any]:
    fields = list(profile.visible_fields or [])
    out: dict[str, Any] = {"profile_id": profile.id, "visible_fields": fields}
    for f in VISIBLE_OPTIONS:
        out[f] = (
            getattr(profile, f) if f in fields else ([] if f in {"skills", "industries"} else None)
        )
    out["remote_ok"] = profile.remote_ok
    if granted and user is not None:
        out.update({"name_fa": user.name, "name_en": user.name_en, "email": user.email})
    return out


async def is_granted(session: AsyncSession, org_id: str | None, profile_id: str) -> bool:
    if not org_id:
        return False
    return (
        await session.scalar(
            select(ContactGrant.id).where(
                ContactGrant.org_id == org_id,
                ContactGrant.profile_id == profile_id,
                ContactGrant.revoked_at.is_(None),
            )
        )
        is not None
    )


def _city_matches(profile_city: str | None, wanted: set[str]) -> bool:
    if not profile_city:
        return False
    key = canonical_city(profile_city)
    folded = fold(profile_city)
    return any(w == key or fold(w) == folded or fold(label(Kind.CITY, w)) == folded for w in wanted)


async def search(
    session: AsyncSession,
    embedder: LocalEmbedder,
    *,
    q: str,
    skills: list[str],
    roles: list[str],
    cities: list[str],
    remote_ok: bool | None,
    min_years: int | None,
    limit: int,
    offset: int,
) -> dict[str, Any]:
    stmt = (
        select(NetworkProfile, User)
        .join(User, User.id == NetworkProfile.user_id)
        .where(NetworkProfile.discoverable.is_(True), User.status == "active")
    )
    if min_years is not None:
        stmt = stmt.where(NetworkProfile.experience_years >= min_years)
    rows = (
        await session.execute(stmt.order_by(NetworkProfile.updated_at.desc()).limit(MAX_CANDIDATES))
    ).all()
    want_skills = _canon_list(skills) | {c.key for c in concepts_of(q, Kind.SKILL)}
    want_cities = {canonical_city(c) or c for c in cities if c.strip()}
    want_roles = {r for r in roles if r}
    candidates: list[tuple[NetworkProfile, float]] = []
    for profile, _ in rows:
        if want_cities and not (
            _city_matches(profile.city, want_cities) or (remote_ok and profile.remote_ok)
        ):
            continue
        if remote_ok and not want_cities and not profile.remote_ok:
            continue
        overlap = len(want_skills & _canon_list(profile.skills or []))
        if want_skills and overlap == 0 and not q.strip():
            continue
        role_hit = (
            1.0
            if want_roles
            and {c.key for c in concepts_of(profile.headline or "", Kind.ROLE)} & want_roles
            else 0.0
        )
        lexical = (overlap / len(want_skills) if want_skills else 0.0) + 0.5 * role_hit
        candidates.append((profile, lexical))
    query_text = " ".join(x for x in [q, " ".join(skills), " ".join(roles)] if x).strip()
    semantic: list[float] = [0.0] * len(candidates)
    if query_text and candidates:
        try:
            qv = await embedder.embed([query_text])
            with_vectors = [i for i, (p, _) in enumerate(candidates) if p.embedding]
            if with_vectors:
                sims = similarity_matrix(
                    qv, [candidates[i][0].embedding or [] for i in with_vectors]
                )[0]
                for pos, i in enumerate(with_vectors):
                    semantic[i] = float(sims[pos])
        except EmbeddingsUnavailable:
            log.warning("network_search_embeddings_unavailable")
    scored = [
        (p, round(0.6 * semantic[i] + 0.4 * lex, 4))
        for i, (p, lex) in enumerate(candidates)
        if not want_skills or lex > 0 or semantic[i] >= 0.45
    ]
    scored.sort(key=lambda x: (-x[1], x[0].id))
    page = scored[offset : offset + limit]
    nxt = str(offset + limit) if offset + limit < len(scored) else None
    return {
        "items": [visible(p) | {"score": s} for p, s in page],
        "total": len(scored),
        "next_cursor": nxt,
    }


async def contact_request(
    session: AsyncSession,
    settings: Settings,
    mailer: Mailer,
    box: SecretBox,
    *,
    org_id: str,
    profile_id: str,
    body: str,
    ref: str | None,
) -> tuple[Message, Conversation]:
    row = (
        await session.execute(
            select(NetworkProfile, User)
            .join(User, User.id == NetworkProfile.user_id)
            .where(NetworkProfile.id == profile_id)
        )
    ).first()
    if row is None:
        raise NetworkError("not-found")
    profile, user = row
    if not profile.discoverable and not await is_granted(session, org_id, profile_id):
        raise NetworkError("not-found")
    org = await session.get(Org, org_id)
    message = Message(
        id=new_id("msg"),
        org_id=org_id,
        product="ahanroba",
        direction="outbound",
        channel="resana_chat",
        kind="contact_request",
        ref=ref,
        recipient=box.seal(user.email, "recipient"),
        contact_hashes={},
        body=body,
        headers={},
        status="delivered",
        sent_at=utcnow(),
        delivered_at=utcnow(),
    )
    session.add(message)
    conversation = Conversation(
        id=new_id("cnv"),
        org_id=org_id,
        profile_id=profile_id,
        message_id=message.id,
        ref=ref,
        status="pending",
    )
    session.add(conversation)
    message.conversation_id = conversation.id
    await session.flush()
    locale = user.locale
    org_name = (org.name_en if locale == "en" and org and org.name_en else org.name) if org else "—"
    await system_mail.send(
        mailer,
        settings,
        to=user.email,
        locale=locale,
        subject=t(locale, "mail.request.subject", org=org_name),
        title=t(locale, "mail.request.subject", org=org_name),
        paragraphs=[t(locale, "mail.request.body", org=org_name), body],
        action=(
            t(locale, "mail.request.review"),
            f"{settings.public_url.rstrip('/')}/me/requests?lang={locale}#{conversation.id}",
        ),
    )
    return message, conversation


async def decide(
    session: AsyncSession, user: User, conversation_id: str, decision: str
) -> Conversation:
    row = (
        await session.execute(
            select(Conversation, NetworkProfile)
            .join(NetworkProfile, NetworkProfile.id == Conversation.profile_id)
            .where(Conversation.id == conversation_id, NetworkProfile.user_id == user.id)
            .with_for_update(of=Conversation)
        )
    ).first()
    if row is None:
        raise NetworkError("not-found")
    conversation, profile = row
    now = utcnow()
    if decision in {"accept", "decline"}:
        if conversation.status != "pending":
            raise NetworkError("invalid-state")
        if conversation.created_at < now - REQUEST_TTL:
            conversation.status = "expired"
            raise NetworkError("invalid-state")
    if decision == "accept":
        grant = await session.scalar(
            select(ContactGrant).where(
                ContactGrant.org_id == conversation.org_id, ContactGrant.profile_id == profile.id
            )
        )
        if grant is None:
            grant = ContactGrant(
                id=new_id("grt"),
                org_id=conversation.org_id,
                profile_id=profile.id,
                conversation_id=conversation.id,
            )
            session.add(grant)
        else:
            grant.revoked_at = None
            grant.conversation_id = conversation.id
        conversation.status = "accepted"
        conversation.decided_at = now
        await session.flush()
        emit(
            session,
            "core.consent.granted",
            {
                "purpose": "contact_request",
                "ref": conversation.ref,
                "profile_id": profile.id,
                "grant_id": grant.id,
                "org_id": conversation.org_id,
            },
            topic=Topics.CORE_CONSENT,
            org_id=conversation.org_id,
            subject=grant.id,
        )
    elif decision == "decline":
        conversation.status = "declined"
        conversation.decided_at = now
        emit(
            session,
            "core.message.received",
            {
                "kind": "contact_request_declined",
                "ref": conversation.ref,
                "message_id": conversation.message_id,
                "org_id": conversation.org_id,
                "channel": "resana_chat",
            },
            topic=Topics.CORE_MESSAGE,
            org_id=conversation.org_id,
            subject=conversation.message_id,
        )
    elif decision == "revoke":
        grant = await session.scalar(
            select(ContactGrant).where(
                and_(
                    ContactGrant.org_id == conversation.org_id,
                    ContactGrant.profile_id == profile.id,
                    ContactGrant.revoked_at.is_(None),
                )
            )
        )
        if grant is None:
            raise NetworkError("invalid-state")
        grant.revoked_at = now
        conversation.status = "revoked"
        emit(
            session,
            "core.consent.revoked",
            {
                "purpose": "contact_request",
                "profile_id": profile.id,
                "org_id": conversation.org_id,
                "grant_id": grant.id,
            },
            topic=Topics.CORE_CONSENT,
            org_id=conversation.org_id,
            subject=grant.id,
        )
    else:
        raise NetworkError("invalid-state")
    return conversation


async def expire_requests(session: AsyncSession) -> int:
    rows = (
        await session.scalars(
            select(Conversation).where(
                Conversation.status == "pending", Conversation.created_at < utcnow() - REQUEST_TTL
            )
        )
    ).all()
    for conversation in rows:
        conversation.status = "expired"
    return len(rows)

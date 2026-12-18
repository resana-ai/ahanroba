"""A profile the Resana browser overlay read on a site (LinkedIn, GitHub, Quera, a job board)
while a recruiter had it open, kept as a talent record.

The person did not give the profile to the company, so the record starts with an unknown lawful
basis and a review task, exactly like a record typed in by hand, and the page it came from is its
evidence. The same page, the same personal profile (GitHub, LinkedIn, Quera) among its links, or
the same email or phone never makes a second record: the existing one gets the new links and,
when asked, joins the pool. When the company connected GitHub in
Core's integrations hub and the profile points at a GitHub account, the record also gets the
languages of that person's public repositories.
"""

import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import select

from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import (
    LawfulBasis,
    PoolSource,
    SourceType,
    TaskKind,
    TimelineKind,
)
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import ContactPoint, Provenance, TalentRecord, Task
from ahanroba_api.services import contactability as cty
from ahanroba_api.services import hub, pools
from ahanroba_api.services.core import (
    add_timeline,
    audit,
    emit_index,
    now,
    org_settings,
    org_text,
    require_record_capacity,
    retention_policy,
)
from ahanroba_api.services.talent import attach_contacts, normalize_contact
from ahanroba_common.crypto import contact_hash
from ahanroba_common.errors import Problem
from ahanroba_common.ids import new_id
from ahanroba_common.lexicon import canonical_city, canonical_skill
from ahanroba_common.normalize import name_key, normalize_fa

LINKS = 20
SKILLS = 50
EXPERIENCES = 20
LANGUAGES = 5
PERSIAN = range(0x0600, 0x0700)
X_HOSTS = {"x.com", "twitter.com", "mobile.twitter.com"}
X_ROUTES = {
    "account",
    "compose",
    "download",
    "explore",
    "hashtag",
    "home",
    "i",
    "intent",
    "jobs",
    "login",
    "logout",
    "messages",
    "notifications",
    "privacy",
    "search",
    "settings",
    "share",
    "signup",
    "tos",
}


@dataclass(frozen=True)
class Captured:
    talent_id: str
    created: bool
    matched_on: str | None
    pool_added: bool | None
    github: dict[str, Any] | None


def page_url(raw: str) -> str:
    """The page address as it is kept: no fragment, no trailing slash, a lower-case host."""
    try:
        parts = urlsplit(raw.strip())
        port = parts.port
    except ValueError as exc:
        raise Problem(422, "validation-error", detail="Invalid profile address") from exc
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Problem(422, "validation-error", detail="source.url must be an http(s) address")
    host = parts.hostname.lower()
    domain = host.removeprefix("www.")
    if domain in X_HOSTS and not port and personal(raw):
        return f"https://x.com/{parts.path.strip('/').lower()}"
    if _linkedin(domain) and not port and personal(raw):
        return f"https://www.linkedin.com{parts.path.rstrip('/')}"
    if ":" in host:
        host = f"[{host}]"
    netloc = f"{host}:{port}" if port else host
    return urlunsplit((parts.scheme, netloc, parts.path.rstrip("/") or "/", parts.query, ""))


def _linkedin(host: str) -> bool:
    return host == "linkedin.com" or host.endswith(".linkedin.com")


def personal(url: str) -> bool:
    """A page that belongs to one person (their GitHub, LinkedIn or Quera profile), so two
    records naming it are the same person; a company or project page is not."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    segments = [s for s in parts.path.split("/") if s]
    if host == "github.com":
        return github_login([url]) is not None
    if host in X_HOSTS:
        handle = parts.path.strip("/").lower()
        return handle not in X_ROUTES and bool(re.fullmatch(r"[a-z0-9_]{1,15}", handle))
    if _linkedin(host):
        return len(segments) == 2 and segments[0] == "in"
    if host == "quera.org":
        return len(segments) == 2 and segments[0] == "profile"
    return False


def github_login(urls: list[str]) -> str | None:
    for url in urls:
        parts = urlsplit(url)
        if (parts.hostname or "").lower().removeprefix("www.") != "github.com":
            continue
        segments = [s for s in parts.path.split("/") if s]
        if len(segments) == 1 and segments[0] not in {"orgs", "features", "about", "login"}:
            return segments[0]
    return None


def _persian(text: str) -> bool:
    return any(ord(ch) in PERSIAN for ch in text)


def _experiences(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    kept = []
    for item in items[:EXPERIENCES]:
        title = str(item.get("title") or "").strip()[:200]
        company = str(item.get("company") or "").strip()[:200]
        if not (title or company):
            continue
        kept.append(
            {
                "title": title or None,
                "company": company or None,
                "from": str(item.get("from") or "")[:20] or None,
                "to": str(item.get("to") or "")[:20] or None,
            }
        )
    return kept


async def _by_contact(ctx: Ctx, contacts: list[dict[str, str]]) -> str | None:
    for contact in contacts:
        value = normalize_contact(contact["type"], contact["value"])
        if value is None:
            continue
        found = await ctx.session.scalar(
            select(ContactPoint.talent_id).where(
                ContactPoint.type == contact["type"],
                ContactPoint.value_hash
                == contact_hash(ctx.services.hash_key, contact["type"], value),
            )
        )
        if found:
            return str(found)
    return None


async def _by_link(ctx: Ctx, url: str) -> TalentRecord | None:
    found: TalentRecord | None = await ctx.session.scalar(
        select(TalentRecord)
        .where(TalentRecord.links.contains([url]), TalentRecord.merged_into.is_(None))
        .with_for_update()
        .limit(1)
    )
    return found


async def _existing(
    ctx: Ctx, url: str, others: list[str], contacts: list[dict[str, str]]
) -> tuple[TalentRecord | None, str | None]:
    by_page = await _by_link(ctx, url)
    if by_page is not None:
        return by_page, "source"
    for other in others:
        if personal(other) and (by_profile := await _by_link(ctx, other)) is not None:
            return by_profile, "profile_link"
    talent_id = await _by_contact(ctx, contacts)
    if talent_id is None:
        return None, None
    record = await ctx.session.get(TalentRecord, talent_id, with_for_update=True)
    while record is not None and record.merged_into:
        record = await ctx.session.get(TalentRecord, record.merged_into, with_for_update=True)
    return record, "email_or_phone" if record is not None else None


def _links(record: TalentRecord, urls: list[str]) -> bool:
    current = list(record.links or [])
    added = [u for u in urls if u not in current][: max(0, LINKS - len(current))]
    if added:
        record.links = [*current, *added]
    return bool(added)


def apply_github(record: TalentRecord, login: str, found: dict[str, Any]) -> dict[str, Any]:
    """The languages of a person's public repositories become skills; the counts are returned."""
    languages = [
        str(item.get("name"))
        for item in (found.get("languages") or [])[:LANGUAGES]
        if isinstance(item, dict) and item.get("name")
    ]
    skills = {canonical_skill(s) for s in languages}
    record.skills = sorted({*(record.skills or []), *skills})[:SKILLS]
    provenance = dict(record.field_provenance or {})
    provenance.setdefault("skills", "github")
    record.field_provenance = provenance
    return {
        "login": login,
        "languages": languages,
        "stars": int(found.get("stars") or 0),
        "repositories": int(found.get("repositories") or 0),
        "last_push": found.get("last_push"),
    }


async def _github(ctx: Ctx, record: TalentRecord, login: str) -> dict[str, Any] | None:
    org, _ = await org_settings(ctx.session, ctx.org_id)
    found = await hub.call(
        ctx.services.settings,
        org,
        "github",
        "signals",
        {"username": login},
        key=f"talent:{record.id}:github:{login.lower()}",
    )
    if not found:
        return None
    signals = apply_github(record, login, found)
    languages = signals["languages"]
    await add_timeline(
        ctx.session,
        ctx.org_id,
        record.id,
        TimelineKind.UPDATED,
        summary=await org_text(
            ctx.session, ctx.org_id, "timeline.github_signals", languages=", ".join(languages)
        ),
        actor_id=ctx.user_id,
        meta={"provider": "github", **{k: v for k, v in signals.items() if k != "login"}},
    )
    return signals


async def capture(
    ctx: Ctx,
    *,
    name: str,
    headline: str | None,
    location: str | None,
    emails: list[str],
    phones: list[str],
    links: list[str],
    skills: list[str],
    summary: str | None,
    experience: list[dict[str, Any]],
    provider: str,
    url: str,
    pool_id: str | None,
) -> Captured:
    ctx.require(Action.EDIT_RECORDS)
    page = page_url(url)
    domain = (urlsplit(page).hostname or "").removeprefix("www.")
    if (domain in X_HOSTS or _linkedin(domain)) and not personal(page):
        raise Problem(422, "validation-error", detail="Open the person's profile to add them")
    others = []
    for raw in links:
        try:
            others.append(page_url(raw))
        except Problem:
            continue
    urls = list(dict.fromkeys([page, *others]))
    contacts = [{"type": "email", "value": e} for e in emails] + [
        {"type": "phone", "value": p} for p in phones
    ]
    record, matched_on = await _existing(ctx, page, urls[1:], contacts)
    created = record is None
    if record is None:
        record = await _create(
            ctx,
            name=name,
            headline=headline,
            location=location,
            urls=urls,
            skills=skills,
            summary=summary,
            experience=experience,
            provider=provider,
            page=page,
            contacts=contacts,
        )
    else:
        if _links(record, urls):
            record.bump()
        await add_timeline(
            ctx.session,
            ctx.org_id,
            record.id,
            TimelineKind.UPDATED,
            summary=await org_text(
                ctx.session, ctx.org_id, "timeline.profile_seen_again", provider=provider
            ),
            actor_id=ctx.user_id,
            meta={"provider": provider, "matched_on": matched_on},
        )
    login = github_login(urls)
    github = await _github(ctx, record, login) if login else None
    await ctx.session.flush()
    emit_index(ctx.session, ctx.org_id, [record.id])
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "talent.captured" if created else "talent.recaptured",
        record.id,
        provider=provider,
        matched_on=matched_on,
    )
    pool_added = None
    if pool_id:
        added = await pools.add_members(ctx, pool_id, [record.id], None, source=PoolSource.MCP)
        pool_added = record.id in added.added
    return Captured(record.id, created, matched_on, pool_added, github)


async def _create(
    ctx: Ctx,
    *,
    name: str,
    headline: str | None,
    location: str | None,
    urls: list[str],
    skills: list[str],
    summary: str | None,
    experience: list[dict[str, Any]],
    provider: str,
    page: str,
    contacts: list[dict[str, str]],
) -> TalentRecord:
    clean = name.strip()
    if not clean:
        raise Problem(422, "validation-error", detail="profile.name is required")
    current = now()
    policy = await retention_policy(ctx.session, ctx.org_id)
    jobs = _experiences(experience)
    talent_id = new_id("tal")
    await require_record_capacity(ctx.services, ctx.session, ctx.org_id)
    record = TalentRecord(
        id=talent_id,
        tenant_id=ctx.org_id,
        name_fa=normalize_fa(clean) if _persian(clean) else None,
        name_en=None if _persian(clean) else clean[:200],
        name_key=name_key(clean),
        headline=(headline or "").strip()[:300] or None,
        location=canonical_city(location) if location else None,
        skills=sorted({canonical_skill(s) for s in skills if s and s.strip()})[:SKILLS],
        companies=list(dict.fromkeys(j["company"] for j in jobs if j["company"]))[:20],
        experiences=jobs,
        links=urls[:LINKS],
        summary=(summary or "").strip()[:4000] or None,
        primary_source=str(SourceType.MANUAL),
        primary_basis=str(LawfulBasis.UNKNOWN),
        owner_id=ctx.user_id,
        last_interaction_at=current,
        retention_until=policy.retention_until(current),
        field_provenance={"*": provider},
    )
    ctx.session.add(record)
    provenance = Provenance(
        id=new_id("prv"),
        tenant_id=ctx.org_id,
        talent_id=talent_id,
        source_type=str(SourceType.MANUAL),
        collected_at=current,
        lawful_basis=str(LawfulBasis.UNKNOWN),
        notice_given=False,
        evidence_ref=page[:300],
        description=f"Profile on {provider}, read in a recruiter's browser"[:500],
        fields=["*"],
        created_by=ctx.user_id,
    )
    ctx.session.add(provenance)
    await ctx.session.flush()
    await attach_contacts(
        ctx.session,
        ctx.services.cipher,
        ctx.services.hash_key,
        ctx.org_id,
        talent_id,
        contacts,
        provenance.id,
    )
    await add_timeline(
        ctx.session,
        ctx.org_id,
        talent_id,
        TimelineKind.IMPORTED,
        summary=await org_text(
            ctx.session, ctx.org_id, "timeline.profile_captured", provider=provider
        ),
        actor_id=ctx.user_id,
        meta={"source": str(SourceType.MANUAL), "provider": provider},
    )
    await cty.recompute(ctx.session, ctx.org_id, [talent_id])
    ctx.session.add(
        Task(
            id=new_id("task"),
            tenant_id=ctx.org_id,
            talent_id=talent_id,
            assignee_id=ctx.user_id,
            kind=TaskKind.REVIEW_UNKNOWN,
            title=await org_text(ctx.session, ctx.org_id, "task.review_unknown"),
        )
    )
    return record

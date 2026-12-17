import asyncio
import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.domain.enums import Channel, LawfulBasis, SourceType, TemplateKind
from ahanroba_api.domain.org_settings import OrgSettings
from ahanroba_api.domain.personalization import Facts, accept_or_fallback, facts_from_record
from ahanroba_api.domain.schedule import SendWindow
from ahanroba_api.domain.templates import LintReport, lint, provenance_sentence, render
from ahanroba_api.models import CampaignStep, Provenance, TalentRecord
from ahanroba_common.normalize import to_fa_digits
from ahanroba_common.platform import CoreError, CoreUnavailable

SMS_PRICE_KEY = "comms:sms_segment_price_irr"


async def org_name(services: Services, org_id: str, locale: str = "en") -> str:
    key = f"orgname:{org_id}:{locale}"
    cached = await services.redis.get(key)
    if cached:
        return cached.decode() if isinstance(cached, bytes) else str(cached)
    try:
        org = await services.platform.org(org_id)
        name = str(org.get("name_en" if locale == "en" else "name") or org_id)
    except CoreError, CoreUnavailable:
        return org_id
    await services.redis.set(key, name, ex=3600)
    return name


def facts_for(record: TalentRecord, locale: str = "en") -> Facts:
    return facts_from_record(
        name=record.name_for(locale),
        headline=record.headline,
        skills=list(record.skills or []),
        experience_years=record.experience_years,
        experiences=list(record.experiences or []),
        city=record.location,
    )


async def ai_json(
    services: Services,
    prompt: str,
    variables: dict[str, Any],
    org_id: str,
    locale: str = "en",
) -> dict[str, Any] | None:
    try:
        out, _ = await asyncio.wait_for(
            services.platform.chat_json(
                f"prompts/ahanroba/{prompt}", variables, org_id=org_id, locale=locale
            ),
            timeout=services.settings.ai_deadline_s,
        )
    except CoreError, CoreUnavailable, TimeoutError:
        return None
    return out


async def personal_line(
    services: Services, record: TalentRecord, org_id: str, locale: str, *, ai: bool = True
) -> tuple[str, str]:
    facts = facts_for(record, locale)
    model_sentence: str | None = None
    ai_down = False
    if ai:
        out = await ai_json(
            services, "personalizer", {"facts": facts.as_dict(), "locale": locale}, org_id, locale
        )
        model_sentence = str(out.get("sentence") or "") or None if out is not None else None
        ai_down = out is None
    sentence, accepted = accept_or_fallback(model_sentence, facts, locale)
    if locale == "fa":
        sentence = to_fa_digits(sentence)
    if accepted:
        return sentence, "model"
    return sentence, "ai_unavailable" if (ai_down or not ai) else "rule"


async def personal_lines(
    services: Services,
    records: Sequence[TalentRecord],
    org_id: str,
    locale: str,
    overrides: dict[str, str],
) -> dict[str, tuple[str, str]]:
    sem = asyncio.Semaphore(8)
    results: dict[str, tuple[str, str]] = {}
    ai_ok = True

    async def one(r: TalentRecord) -> None:
        nonlocal ai_ok
        if r.id in overrides:
            results[r.id] = (overrides[r.id], "edited")
            return
        async with sem:
            line, source = await personal_line(services, r, org_id, locale, ai=ai_ok)
            if source == "ai_unavailable":
                ai_ok = False
            results[r.id] = (line, source)

    await asyncio.gather(*(one(r) for r in records))
    return results


def _provenance_rank(p: Provenance) -> tuple[bool, datetime]:
    return p.lawful_basis == LawfulBasis.EXPLICIT_CONSENT, p.collected_at or datetime.min.replace(
        tzinfo=UTC
    )


async def primary_provenance(
    session: AsyncSession, talent_ids: Sequence[str]
) -> dict[str, Provenance]:
    rows = (
        await session.scalars(
            select(Provenance).where(
                Provenance.talent_id.in_(list(talent_ids)), Provenance.superseded_by.is_(None)
            )
        )
    ).all()
    grouped: dict[str, list[Provenance]] = {}
    for p in rows:
        grouped.setdefault(p.talent_id, []).append(p)
    return {tid: max(items, key=_provenance_rank) for tid, items in grouped.items()}


def provenance_for(p: Provenance | None, org: str, locale: str) -> str:
    if p is None:
        return provenance_sentence(SourceType.MANUAL, LawfulBasis.UNKNOWN, None, org, locale)
    collected: date | None = p.collected_at.date() if p.collected_at else None
    return provenance_sentence(p.source_type, p.lawful_basis, collected, org, locale)


@dataclass(frozen=True)
class RenderContext:
    org: str
    role_title: str
    signature: str
    locale: str
    preview_url: str


def variables(
    record: TalentRecord,
    line: str,
    prov: str,
    rc: RenderContext,
    urls: dict[str, str] | None = None,
) -> dict[str, str]:
    name = record.name_fa if rc.locale == "fa" else (record.name_en or record.name_fa)
    first = (name or "").split()[0] if name else ""
    links = urls or {}
    return {
        "first_name": first,
        "personal_line": line,
        "provenance": prov,
        "org_name": rc.org,
        "role_title": rc.role_title,
        "signature": rc.signature,
        "sender_name": rc.signature.split("\n")[0] if rc.signature else rc.org,
        "sender_title": "",
        "unsubscribe_url": links.get("unsubscribe_url", rc.preview_url),
        "preference_url": links.get("preference_url", rc.preview_url),
        "interested_url": links.get("interested_url", rc.preview_url),
        "not_now_url": links.get("not_now_url", rc.preview_url),
        "list_unsubscribe_url": links.get("list_unsubscribe_url", rc.preview_url),
    }


def render_step(step: CampaignStep, vars_: dict[str, str]) -> tuple[str | None, str]:
    return (render(step.subject, vars_) if step.subject else None), render(step.body, vars_)


async def lint_steps(
    services: Services, steps: Sequence[CampaignStep], kind: TemplateKind, org_id: str
) -> LintReport:
    combined: list[Any] = []
    for step in steps:
        out = await ai_json(
            services, "template_linter", {"text": f"{step.subject or ''}\n{step.body}"}, org_id
        )
        model = [dict(v) for v in (out or {}).get("violations", []) if isinstance(v, dict)]
        report = lint(
            step.body,
            channel=Channel(step.channel),
            kind=kind,
            subject=step.subject,
            model_violations=model,
        )
        combined.extend(report.violations)
    return LintReport(tuple(dict.fromkeys(combined)))


def window_from(settings: OrgSettings, holidays: frozenset[date] = frozenset()) -> SendWindow:
    sh, sm = (int(x) for x in settings.send_hours_start.split(":"))
    eh, em = (int(x) for x in settings.send_hours_end.split(":"))
    return SendWindow(
        start=time(sh, sm),
        end=time(eh, em),
        closed_weekdays=frozenset({4}) if settings.skip_fridays else frozenset(),
        holidays=holidays if settings.skip_holidays else frozenset(),
    )


def sms_cost(
    steps: Sequence[CampaignStep], recipients_by_channel: dict[str, int], segment_price: int
) -> int:
    total = 0
    for step in steps:
        if step.channel == Channel.SMS:
            segments = max(1, math.ceil(len(step.body) / 70))
            total += segments * recipients_by_channel.get("sms", 0) * segment_price
    return total

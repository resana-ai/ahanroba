import time
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

import structlog
from sqlalchemy import select

from ahanroba_agent.container import Services
from ahanroba_agent.db import LedgerEntry, MissionRun
from ahanroba_common.grounding import screen_plan, settle_assessment
from ahanroba_common.internal import ApiRejected, ApiUnavailable
from ahanroba_common.mission_retry import confirmed
from ahanroba_common.mission_retry import resumable as resumable
from ahanroba_common.normalize import to_fa_digits
from ahanroba_common.personalization import Facts, accept_or_fallback
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.sensitive import detect_sensitive_terms

log = structlog.get_logger()
TERMINAL = {"cancelled", "completed", "shortlist_ready", "budget_exhausted"}
# Mission outcome -> the run state Resana Core keeps (queued, running, awaiting_approval,
# succeeded, failed, cancelled, budget_exhausted).
RUN_STATE = {"shortlist_ready": "succeeded", "budget_exhausted": "budget_exhausted"}


class Stop(Exception):
    pass


class Paused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass
class Candidate:
    ref: str
    source: str
    facts: dict[str, Any]
    contactability: dict[str, str]
    freshness: str | None = None
    stale: bool = False
    score: float = 0.0
    reasons: list[dict[str, Any]] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    evidence: list[dict[str, Any]] = field(default_factory=list)
    draft: str | None = None


def draft_message(first_name: str | None, sentence: str, org: str, title: str, locale: str) -> str:
    if locale == "fa":
        greeting = f"سلام {first_name}،" if first_name else "سلام،"
        where = f" در {org}" if org else ""
        closing = f"ما{where} برای نقش «{title}» دنبال همکار هستیم؛ اگر مایل باشید کوتاه صحبت کنیم."
        return f"{greeting}\n{to_fa_digits(sentence)}\n{closing}"
    greeting = f"Hi {first_name}," if first_name else "Hi,"
    where = f" at {org}" if org else ""
    closing = f"We{where} are looking for a {title}; if you are interested, we would love a short conversation."
    return f"{greeting}\n{sentence}\n{closing}"


def _charge(usage: dict[str, Any]) -> tuple[int, int]:
    """Only a provider price in rials, or a verified free call, fits a rial budget."""
    raw = usage.get("cost")
    if raw is None:
        if usage.get("cost_usd", 0) != 0:
            raise Paused("cost_currency_unavailable")
        return 0, 0
    if not isinstance(raw, dict) or raw.get("currency") != "IRR":
        raise Paused("cost_currency_unavailable")
    amount, refund = raw.get("amount"), raw.get("refund", 0)
    if type(amount) is not int or type(refund) is not int or not 0 <= refund <= amount <= 10**14:
        raise Paused("invalid_cost")
    return amount, refund


def _cost(usage: dict[str, Any]) -> int:
    amount, refund = _charge(usage)
    return amount - refund


def _ledger_line(run: MissionRun, row: LedgerEntry, approval_id: str | None) -> dict[str, Any]:
    line: dict[str, Any] = {
        "run_ref": run.core_run_ref,
        "product": "ahanroba",
        "subject_ref": row.mission_id,
        "step": row.step,
        "action": row.action,
        "detail": row.detail,
        "cost": None,
        "at": row.at.isoformat() if row.at else None,
    }
    # A final summary already contains the sum of the individual operations.
    if row.action.startswith("ai."):
        if "amount_irr" in row.detail:
            line["cost"] = {
                "kind": "mission_settlement",
                "currency": "IRR",
                "receipt": f"debit_{row.id}",
                "amount": row.detail["amount_irr"],
                "refund": row.detail["refund_irr"],
            }
            if row.action != "ai.mission_planner":
                line["approval_id"] = approval_id
        else:
            line["cost"] = row.cost  # old rows do not prove the original gross amount
    return line


def _requirements(preview: dict[str, Any]) -> tuple[list[str], list[str], list[dict[str, str]]]:
    reqs = [
        r
        for r in preview.get("requirements") or []
        if r.get("text") and not detect_sensitive_terms(r["text"])
    ]
    must = [r["text"] for r in reqs if r.get("kind", "must") == "must"]
    nice = [r["text"] for r in reqs if r.get("kind") == "nice"]
    return must, nice, reqs


class Playbook:
    def __init__(self, services: Services) -> None:
        self.s = services

    async def _mission(self, tenant_id: str, mission_id: str) -> dict[str, Any]:
        return await self.s.api.call(
            "GET", f"/internal/v1/missions/{mission_id}", params={"tenant_id": tenant_id}
        )

    async def _patch(self, tenant_id: str, mission_id: str, **values: Any) -> bool:
        out = await self.s.api.call(
            "PATCH", f"/internal/v1/missions/{mission_id}", json={"tenant_id": tenant_id, **values}
        )
        return bool(out.get("stop"))

    async def _run(self, tenant_id: str, mission_id: str) -> MissionRun:
        async with self.s.sessionmaker() as session, session.begin():
            run = await session.get(MissionRun, mission_id)
            if run is None:
                run = MissionRun(
                    mission_id=mission_id,
                    tenant_id=tenant_id,
                    status="planning",
                    stage="plan",
                    queries_done=[],
                    seen=[],
                    assessed=0,
                    ai_cost=0,
                    attempts=0,
                )
                session.add(run)
            run.attempts += 1
            return run

    async def _save(self, run: MissionRun) -> None:
        async with self.s.sessionmaker() as session, session.begin():
            await session.merge(run)

    async def _ledger(
        self, run: MissionRun, step: str, action: str, cost: int = 0, **detail: Any
    ) -> None:
        async with self.s.sessionmaker() as session, session.begin():
            session.add(
                LedgerEntry(
                    mission_id=run.mission_id,
                    tenant_id=run.tenant_id,
                    step=step,
                    action=action,
                    detail=detail,
                    cost=cost,
                    synced=False,
                )
            )

    async def sync_ledger(self, run: MissionRun) -> None:
        # Core accepts at most 500 entries. Commit each acknowledged page and keep the
        # rest pending if a later call fails. Serialize two workers reading the same mission.
        while True:
            async with self.s.sessionmaker() as session, session.begin():
                rows = (
                    await session.scalars(
                        select(LedgerEntry)
                        .where(
                            LedgerEntry.tenant_id == run.tenant_id,
                            LedgerEntry.mission_id == run.mission_id,
                            LedgerEntry.synced.is_(False),
                        )
                        .order_by(LedgerEntry.id)
                        .limit(500)
                        .with_for_update()
                    )
                ).all()
                if not rows:
                    return
                brief = await session.scalar(
                    select(LedgerEntry.detail)
                    .where(
                        LedgerEntry.tenant_id == run.tenant_id,
                        LedgerEntry.mission_id == run.mission_id,
                        LedgerEntry.action == "brief_ready",
                    )
                    .order_by(LedgerEntry.id.desc())
                    .limit(1)
                )
                approval_id = (brief or {}).get("approval_ref")
                entries = [_ledger_line(run, row, approval_id) for row in rows]
                try:
                    await self.s.platform.agent_ledger(entries, org_id=run.tenant_id)
                except CoreError, CoreUnavailable:
                    log.warning("ledger_sync_failed", mission_id=run.mission_id)
                    return
                for r in rows:
                    r.synced = True
                if len(rows) < 500:
                    return

    async def _chat(
        self, run: MissionRun, prompt: str, variables: dict[str, Any], step: str
    ) -> dict[str, Any]:
        try:
            out, usage = await self.s.platform.chat_json(
                f"prompts/ahanroba/{prompt}", variables, org_id=run.tenant_id
            )
        except CoreUnavailable as exc:
            raise Paused("ai_unavailable") from exc
        amount, refund = _charge(usage)
        cost = amount - refund
        run.ai_cost += cost
        recorded = usage.get("cost") is not None or usage.get("cost_usd") == 0
        detail = {"amount_irr": amount, "refund_irr": refund} if recorded else {}
        await self._ledger(run, step, f"ai.{prompt}", cost, **detail)
        return out

    async def _report(self, run: MissionRun, status: str, reason: str | None = None) -> None:
        """Tell Resana Core where the run is; its run list and approval inbox read this."""
        if not run.core_run_ref:
            return
        try:
            await self.s.platform.update_agent_run(
                run.core_run_ref, {"status": status, "reason": reason}, org_id=run.tenant_id
            )
        except CoreError, CoreUnavailable:
            log.warning("run_state_not_reported", mission_id=run.mission_id, status=status)

    async def _pause(
        self, run: MissionRun, reason: str, *, expected_version: int | None = None
    ) -> None:
        try:
            if await self._patch(
                run.tenant_id,
                run.mission_id,
                status="paused",
                status_reason=reason,
                expected_version=expected_version,
                agent_run_ref=run.core_run_ref,
            ):
                return
        except ApiRejected, ApiUnavailable:
            log.warning("pause_patch_failed", mission_id=run.mission_id)
        run.status = "paused"
        run.last_error = reason
        await self._save(run)
        await self._ledger(run, run.stage, "paused", reason=reason)
        if not resumable(reason):
            await self._report(run, "failed", reason)
        log.warning("mission_paused", mission_id=run.mission_id, reason=reason)

    async def plan(
        self, tenant_id: str, mission_id: str, *, retry_version: int | None = None
    ) -> None:
        mission = await self._mission(tenant_id, mission_id)
        if retry_version is None:
            if mission["status"] != "draft":
                return
        elif (
            mission["status"] != "paused"
            or mission.get("version") != retry_version
            or not resumable(mission.get("status_reason"))
            or mission.get("brief_preview") is not None
        ):
            return
        run = await self._run(tenant_id, mission_id)
        try:
            if run.core_run_ref is None:
                started = await self.s.platform.start_agent_run(
                    {
                        "product": "ahanroba",
                        "kind": "sourcing_mission",
                        "subject_ref": mission_id,
                        "requested_by": mission["created_by"],
                        "title": mission["title"],
                        "budget": {"max_ai_cost": 2_000_000, **(mission.get("budget") or {})},
                    },
                    org_id=tenant_id,
                    key=f"run:{mission_id}",
                )
                run.core_run_ref = str(started.get("run_id"))
                await self._save(run)
            out = await self._chat(
                run,
                "mission_planner",
                {
                    "brief": mission["brief"],
                    "must_have": mission["must_have"],
                    "nice_to_have": mission["nice_to_have"],
                },
                "plan",
            )
            preview = screen_plan(out)
            approval = await self.s.platform.create_approval(
                {
                    "product": "ahanroba",
                    "kind": "mission_brief",
                    "action_class": "write",
                    "subject_ref": mission_id,
                    "title": mission["title"],
                    "summary": ("، " if mission.get("locale") == "fa" else ", ").join(
                        str(r["text"]) for r in preview["requirements"]
                    )[:500],
                    "approver_ids": [mission["created_by"]],
                    "requested_by": "ahanroba-agent",
                    "payload": preview,
                },
                org_id=tenant_id,
                key=f"brief:{mission_id}",
            )
        except Paused as exc:
            await self._pause(run, exc.reason, expected_version=mission["version"])
            return
        except CoreError as exc:
            await self._pause(run, f"core_error_{exc.status}", expected_version=mission["version"])
            return
        except CoreUnavailable:
            await self._pause(run, "core_unavailable", expected_version=mission["version"])
            return
        preview["approval_id"] = approval.get("approval_id")
        if await self._patch(
            tenant_id,
            mission_id,
            expected_version=mission["version"],
            status="brief_pending",
            brief_preview=preview,
            agent_run_ref=run.core_run_ref,
            ai_cost=run.ai_cost,
        ):
            return
        run.status, run.stage = "brief_pending", "search"
        await self._save(run)
        await self._ledger(
            run,
            "plan",
            "brief_ready",
            queries=len(preview["queries"]),
            requirements=len(preview["requirements"]),
            approval_ref=preview["approval_id"],
        )
        await self._report(run, "awaiting_approval")
        await self.sync_ledger(run)

    async def _search(
        self, run: MissionRun, mission: dict[str, Any], query: str
    ) -> tuple[list[str], list[dict[str, Any]]]:
        scope = {"own", "network"} & set(mission.get("sources") or ["own"])
        own: list[str] = []
        network: list[dict[str, Any]] = []
        body = {
            "tenant_id": run.tenant_id,
            "user_id": mission["created_by"],
            "query": query,
            "scope": "both" if scope == {"own", "network"} else next(iter(scope), "own"),
            "limit": self.s.settings.search_limit,
        }
        try:
            result = await self.s.search.call("POST", "/internal/v1/search", json=body)
        except ApiUnavailable as exc:
            raise Paused("search_unavailable") from exc
        except ApiRejected as exc:
            await self._ledger(run, "search", "query_rejected", query=query, status=exc.status)
            return [], []
        if result.get("own"):
            own = [i["talent_id"] for i in result["own"].get("items", [])]
        if result.get("network"):
            network = list(result["network"].get("items", []))
        await self._ledger(run, "search", "query", query=query, own=len(own), network=len(network))
        return own, network

    async def _screen(
        self, run: MissionRun, mission: dict[str, Any], ids: list[str], excluded: Counter[str]
    ) -> list[Candidate]:
        if not ids:
            return []
        out = await self.s.api.call(
            "POST",
            "/internal/v1/talent/screen",
            json={
                "tenant_id": run.tenant_id,
                "ids": ids,
                "off_limits_extra": mission.get("off_limits") or [],
            },
        )
        kept: list[Candidate] = []
        for tid, verdict in out.get("items", {}).items():
            if not verdict.get("eligible"):
                excluded.update(verdict.get("reasons") or ["not_eligible"])
                continue
            kept.append(
                Candidate(
                    tid,
                    "own",
                    verdict.get("facts") or {},
                    verdict.get("contactability") or {},
                    verdict.get("freshness"),
                    bool(verdict.get("stale")),
                )
            )
        return kept

    async def _assess(
        self,
        run: MissionRun,
        cand: Candidate,
        must: list[str],
        nice: list[str],
        reqs: list[dict[str, str]],
    ) -> None:
        facts = {
            k: cand.facts[k]
            for k in ("headline", "skills", "experience_years", "industries", "city", "experiences")
            if cand.facts.get(k) not in (None, "", [])
        }
        try:
            match = await self.s.platform.match_score(
                {"must_have": must, "nice_to_have": nice}, facts
            )
        except CoreUnavailable as exc:
            raise Paused("matching_unavailable") from exc
        assessed = settle_assessment(
            await self._chat(
                run, "candidate_assessor", {"requirements": reqs, "candidate": facts}, "assess"
            ),
            reqs,
            facts,
        )
        cand.score = float(match.get("score", 0.0))
        cand.evidence = assessed["evidence"] or list(match.get("evidence") or [])
        cand.reasons = assessed["reasons"]
        cand.gaps = assessed["gaps"]
        run.assessed += 1

    async def _draft(
        self, run: MissionRun, cand: Candidate, org: str, title: str, locale: str
    ) -> None:
        skills = tuple(cand.facts.get("skills") or [])
        facts = Facts(
            cand.facts.get("first_name") if cand.source == "own" else None,
            cand.facts.get("headline"),
            skills[:5],
            cand.facts.get("experience_years"),
            next(
                (e.get("company") for e in cand.facts.get("experiences") or [] if e.get("current")),
                None,
            ),
            cand.facts.get("city"),
        )
        out = await self._chat(
            run,
            "personalizer",
            {"facts": facts.as_dict(), "role_title": title, "locale": locale},
            "draft",
        )
        sentence, _ = accept_or_fallback(str(out.get("sentence") or ""), facts, locale)
        cand.draft = draft_message(facts.first_name, sentence, org, title, locale)

    async def run(
        self, tenant_id: str, mission_id: str, *, retry_version: int | None = None
    ) -> None:
        mission = await self._mission(tenant_id, mission_id)
        if mission["status"] != "running":
            return
        if retry_version is not None and (
            mission.get("version") != retry_version or not confirmed(mission.get("brief_preview"))
        ):
            return
        run = await self._run(tenant_id, mission_id)
        run.status = "running"
        await self._report(run, "running")
        started = time.monotonic()
        settings = self.s.settings
        budget = mission.get("budget") or {}
        max_assessed = int(budget.get("max_assessed", 200))
        max_cost = int(budget.get("max_ai_cost", 2_000_000))
        must, nice, reqs = _requirements(mission.get("brief_preview") or {})
        queries = list(
            (mission.get("brief_preview") or {}).get("queries") or [mission["brief"][:300]]
        )
        excluded: Counter[str] = Counter(
            mission.get("progress", {}).get("excluded_by_reason") or {}
        )
        exhausted = timed_out = False
        try:
            own_ids: list[str] = []
            network: dict[str, dict[str, Any]] = {}
            for q in queries:
                own, net = await self._search(run, mission, q)
                own_ids.extend(i for i in own if i not in own_ids)
                for item in net:
                    network.setdefault(item["network_ref"], item)
                if q not in run.queries_done:
                    run.queries_done = [*run.queries_done, q]
                await self._save(run)
            already = set(mission.get("shortlisted_refs") or [])
            fresh_own = [i for i in own_ids if i not in already and i not in run.seen]
            candidates = await self._screen(run, mission, fresh_own, excluded)
            off = [o.casefold() for o in mission.get("off_limits") or []]
            for ref, item in network.items():
                if ref in already or ref in run.seen:
                    continue
                if any(o and o in str(item.get("headline") or "").casefold() for o in off):
                    excluded["off_limits"] += 1
                    continue
                facts = {
                    k: item.get(k)
                    for k in ("headline", "skills", "experience_years", "industries", "city")
                }
                candidates.append(Candidate(ref, "network", facts, {"request": "allowed"}))
            if await self._patch(
                tenant_id,
                mission_id,
                progress={
                    "stage": "assessing",
                    "found": len(candidates),
                    "assessed": run.assessed,
                    "excluded": sum(excluded.values()),
                    "excluded_by_reason": dict(excluded),
                    "shortlisted": 0,
                },
            ):
                raise Stop
            ranked: list[Candidate] = []
            for index, cand in enumerate(candidates, start=1):
                if run.assessed >= max_assessed or run.ai_cost >= max_cost:
                    exhausted = True
                    break
                if time.monotonic() - started > settings.max_runtime_s:
                    timed_out = True
                    break
                await self._assess(run, cand, must, nice, reqs)
                run.seen = [*run.seen, cand.ref]
                if cand.score >= settings.min_score:
                    ranked.append(cand)
                else:
                    excluded["low_match"] += 1
                if index % settings.progress_every == 0:
                    await self._save(run)
                    stop = await self._patch(
                        tenant_id,
                        mission_id,
                        progress={
                            "stage": "assessing",
                            "found": len(candidates),
                            "assessed": run.assessed,
                            "excluded": sum(excluded.values()),
                            "excluded_by_reason": dict(excluded),
                            "shortlisted": len(ranked),
                        },
                        ai_cost=run.ai_cost,
                    )
                    if stop:
                        raise Stop
            ranked.sort(key=lambda c: (-c.score, c.stale, c.ref))
            top = ranked[: int(mission.get("target_count") or 25)]
            org_info: dict[str, Any] = {}
            try:
                org_info = await self.s.platform.org(tenant_id)
            except CoreError, CoreUnavailable:
                org_info = {}
            locale = str(mission.get("locale") or "en")
            org = str(
                org_info.get("name_en" if locale == "en" else "name") or org_info.get("name") or ""
            )
            for cand in top:
                await self._draft(run, cand, org, mission["title"], locale)
            items = [
                {
                    "talent_ref": c.ref,
                    "rank": rank,
                    "score": round(c.score, 4),
                    "headline": c.facts.get("headline"),
                    "reasons": c.reasons,
                    "gaps": c.gaps,
                    "evidence": c.evidence,
                    "contactability": c.contactability,
                    "freshness": c.freshness,
                    "draft_message": c.draft,
                }
                for rank, c in enumerate(top, start=len(already) + 1)
            ]
            for start in range(0, len(items), 50):
                out = await self.s.api.call(
                    "POST",
                    f"/internal/v1/missions/{mission_id}/shortlist",
                    json={"tenant_id": tenant_id, "items": items[start : start + 50]},
                )
                if out.get("stop"):
                    raise Stop
            await self._ledger(run, "shortlist", "added", count=len(items))
            short = len(already) + len(items) < int(mission.get("target_count") or 25)
            status = "budget_exhausted" if (exhausted or timed_out) and short else "shortlist_ready"
            reason = "timeout" if timed_out else ("budget" if exhausted else None)
            if await self._patch(
                tenant_id,
                mission_id,
                progress={
                    "stage": "done",
                    "found": len(candidates),
                    "assessed": run.assessed,
                    "excluded": sum(excluded.values()),
                    "excluded_by_reason": dict(excluded),
                    "shortlisted": len(already) + len(items),
                },
                ai_cost=run.ai_cost,
            ):
                raise Stop
            final = await self.s.api.call(
                "POST",
                f"/internal/v1/missions/{mission_id}/finalize",
                json={"tenant_id": tenant_id, "status": status, "reason": reason},
            )
            if final.get("status") != status:
                raise Stop
            run.status, run.stage = status, "done"
            await self._save(run)
            await self._ledger(
                run,
                "finalize",
                status,
                reason=reason,
                assessed=run.assessed,
                total_cost_irr=run.ai_cost,
                approval_ref=final.get("approval_request_id"),
            )
            await self._report(run, RUN_STATE[status], reason)
        except Stop:
            run.status = "cancelled"
            await self._save(run)
            await self._ledger(run, run.stage, "stopped")
            await self._report(run, "cancelled", "stopped")
        except Paused as exc:
            await self._pause(run, exc.reason)
        except CoreError as exc:
            await self._pause(run, f"core_error_{exc.status}")
        except CoreUnavailable:
            await self._pause(run, "core_unavailable")
        finally:
            await self.sync_ledger(run)

    async def cancel(self, tenant_id: str, mission_id: str) -> None:
        async with self.s.sessionmaker() as session, session.begin():
            run = await session.get(MissionRun, mission_id)
            if run is None:
                return
            run.status = "cancelled"
            session.add(
                LedgerEntry(
                    mission_id=mission_id,
                    tenant_id=tenant_id,
                    step=run.stage,
                    action="cancelled",
                    detail={},
                    cost=0,
                    synced=False,
                )
            )
        await self._report(run, "cancelled")
        await self.sync_ledger(run)

    async def resume(
        self, tenant_id: str, mission_id: str, *, version: object, reason: object
    ) -> bool:
        if type(version) is not int or version < 1 or not resumable(reason):
            return False
        result = await self.s.api.call(
            "PATCH",
            f"/internal/v1/missions/{mission_id}",
            json={"tenant_id": tenant_id, "retry_version": version, "retry_reason": reason},
        )
        if result.get("stop") is not False or result.get("version") != version + 1:
            return False
        return (result.get("retry"), result.get("status")) in {
            ("plan", "paused"),
            ("run", "running"),
        }

"""Review criteria against current permitted profile fields without overwriting a sourcing run."""

from typing import Any

from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import LawfulBasis, RecordStatus
from ahanroba_api.domain.records import matches_off_limits
from ahanroba_api.domain.roles import Action
from ahanroba_api.models import ShortlistItem, SourcingMission, TalentRecord
from ahanroba_api.schemas.work import CriterionReview, MatchProof, MatchReview, MatchReviewIn
from ahanroba_api.services import network, talent
from ahanroba_api.services.core import audit, now
from ahanroba_common.errors import Problem
from ahanroba_common.grounding import settle_assessment
from ahanroba_common.lexicon import canonical_skill
from ahanroba_common.normalize import fold
from ahanroba_common.sensitive import detect_sensitive_terms


def permitted(record: TalentRecord, blocked: list[str]) -> bool:
    return (
        record.status == RecordStatus.ACTIVE
        and not record.merged_into
        and record.primary_basis != LawfulBasis.UNKNOWN
        and (record.retention_until is None or record.retention_until > now())
        and not matches_off_limits(record.companies or [], blocked)
    )


def requirements(mission: SourcingMission) -> tuple[list[str], list[str]]:
    confirmed = (mission.brief_preview or {}).get("requirements")
    if confirmed is None:
        return list(mission.must_have), list(mission.nice_to_have)
    return (
        [r["text"] for r in confirmed if r.get("text") and r.get("kind", "must") == "must"],
        [r["text"] for r in confirmed if r.get("text") and r.get("kind") == "nice"],
    )


def facts(profile: Any, *, local: bool) -> dict[str, Any]:
    # This list deliberately excludes names, contact details, résumé text and private notes.
    return {
        "skills": [canonical_skill(str(s)) for s in profile.skills or []],
        "experience_years": profile.experience_years,
        "headline": profile.headline,
        "industries": profile.industries,
        "city": profile.location if local else profile.city,
    }


def evaluate(
    required: list[str], preferred: list[str], candidate: dict[str, Any]
) -> CriterionReview:
    # Keep the original ranking separate. This count uses only verifiable fields.
    criteria = [*required, *preferred]
    proof: list[MatchProof] = []
    missing: list[str] = []
    for text in criteria:
        assessment = settle_assessment({}, [{"kind": "must", "text": text}], candidate)
        found = [MatchProof.model_validate(row) for row in assessment["evidence"]]
        if not found:
            # Exact terms support role-specific tools outside the lexicon and city names.
            for field in ("skills", "city", "industries", "headline"):
                raw = candidate.get(field)
                values = raw if isinstance(raw, list) else [raw]
                if any(v and fold(str(v)) == fold(text) for v in values):
                    found.append(MatchProof(requirement=text, field=field, value=text))
                    break
        if found:
            proof.extend(found)
        else:
            missing.append(text)
    return CriterionReview(
        must_have=required,
        nice_to_have=preferred,
        covered=len(criteria) - len(missing),
        missing=missing,
        evidence=proof,
    )


async def compare(
    ctx: Ctx, mission: SourcingMission, item_id: str, body: MatchReviewIn
) -> MatchReview:
    item = await ctx.session.get(ShortlistItem, item_id)
    if not item or item.mission_id != mission.id or not item.talent_ref:
        raise Problem(404, "not-found")
    ref = item.talent_ref
    must, nice = requirements(mission)
    revised_must = [t.strip() for t in (body.must_have if body.must_have is not None else must)]
    revised_nice = [
        t.strip() for t in (body.nice_to_have if body.nice_to_have is not None else nice)
    ]
    revised = [*revised_must, *revised_nice]
    if any(detect_sensitive_terms(t) for t in [*must, *nice, *revised]):
        raise Problem(422, "sensitive-filter-rejected")
    if not revised or not all(revised) or len({fold(t) for t in revised}) != len(revised):
        raise Problem(
            422, "validation-error", detail="Use at least one distinct, non-empty criterion"
        )
    charged = False
    if item.source == "own" and ref.startswith("tal_"):
        ctx.require(Action.VIEW_RECORDS)
        record = await talent.load(ctx, ref)
        if not permitted(record, await talent.off_limits_names(ctx.session) + mission.off_limits):
            raise Problem(404, "not-found")
        candidate = facts(record, local=True)
    elif item.source == "network" and ref.startswith("network:") and ref.removeprefix("network:"):
        # The normal profile path rechecks discoverability, field visibility and view limits.
        profile = await network.view_profile(ctx, ref.removeprefix("network:"))
        charged = profile.charged
        candidate = facts(profile, local=False)
    else:
        raise Problem(404, "not-found")
    result = MatchReview(
        profile_ref=ref,
        charged=charged,
        before=evaluate(must, nice, candidate),
        after=evaluate(revised_must, revised_nice, candidate),
    )
    audit(
        ctx.session,
        ctx.org_id,
        ctx.user_id,
        "shortlist.evidence_reviewed",
        item.id,
        mission_id=mission.id,
    )
    return result

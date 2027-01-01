from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Response, status

from ahanroba_api.api.deps import (
    CampaignsRead,
    CampaignsWrite,
    Idem,
    InboxRead,
    InboxWrite,
    Member,
    MissionsRead,
    MissionsWrite,
)
from ahanroba_api.campaigns import lifecycle
from ahanroba_api.campaigns import senders as senders_svc
from ahanroba_api.campaigns import service as campaign_svc
from ahanroba_api.domain.enums import PauseReason
from ahanroba_api.domain.roles import is_admin
from ahanroba_api.http import AhanrobaRoute, IfMatch, etag_for
from ahanroba_api.schemas.work import (
    ApprovalDecisionIn,
    ApprovalOut,
    AssignIn,
    BriefConfirmIn,
    BulkDecisionIn,
    CampaignIn,
    CampaignOut,
    CampaignPatch,
    CampaignStats,
    ClassifyIn,
    ConfirmReturn,
    DecisionIn,
    EnrollmentOut,
    LaunchIn,
    LaunchOut,
    MailboxConnection,
    MatchReview,
    MatchReviewIn,
    MissionIn,
    MissionOut,
    MissionTemplateIn,
    MissionTemplateOut,
    PersonalLineIn,
    PreviewOut,
    ReplyOut,
    ReplyThread,
    SenderHealthOut,
    SenderIn,
    SenderOut,
    SenderPatch,
    ShortlistItemOut,
    StepsIn,
    TemplateIn,
    TemplateOut,
    TemplatePatch,
)
from ahanroba_api.services import admin as admin_svc
from ahanroba_api.services import inbox as inbox_svc
from ahanroba_api.services import match_review
from ahanroba_api.services import missions as missions_svc
from ahanroba_api.services.core import audit
from ahanroba_common.pagination import Page

router = APIRouter(route_class=AhanrobaRoute)
Limit_ = Annotated[int, Query(ge=1, le=100)]


@router.get("/campaigns", tags=["campaigns"])
async def list_campaigns(
    ctx: CampaignsRead,
    status_: Annotated[
        Literal["draft", "pending_approval", "running", "paused", "completed", "cancelled"] | None,
        Query(alias="status"),
    ] = None,
    goal: Literal["outreach", "nurture", "re_permission"] | None = None,
    limit: Limit_ = 20,
    cursor: str | None = None,
    q: Annotated[
        str | None,
        Query(
            max_length=100,
            description="Words in the campaign name or role title. Filters are applied before pagination.",
        ),
    ] = None,
    count_only: Annotated[
        bool,
        Query(
            description="Return only the filtered total without campaign details. Pagination is ignored."
        ),
    ] = False,
) -> Page[CampaignOut]:
    return await campaign_svc.list_campaigns(
        ctx, status_, goal, limit, cursor, q=q, count_only=count_only
    )


@router.post(
    "/campaigns", status_code=status.HTTP_201_CREATED, tags=["campaigns"], dependencies=[Idem]
)
async def create_campaign(body: CampaignIn, ctx: CampaignsWrite, response: Response) -> CampaignOut:
    out = await campaign_svc.create(ctx, body)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.get("/campaigns/{campaign_id}", tags=["campaigns"])
async def get_campaign(campaign_id: str, ctx: CampaignsRead, response: Response) -> CampaignOut:
    c = await campaign_svc.load(ctx, campaign_id)
    response.headers["ETag"] = etag_for(c.version)
    return await campaign_svc.to_out(ctx.session, c)


@router.patch("/campaigns/{campaign_id}", tags=["campaigns"])
async def patch_campaign(
    campaign_id: str,
    body: CampaignPatch,
    ctx: CampaignsWrite,
    response: Response,
    if_match: IfMatch,
) -> CampaignOut:
    out = await campaign_svc.update(ctx, campaign_id, body, if_match)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.put("/campaigns/{campaign_id}/steps", tags=["campaigns"])
async def steps(campaign_id: str, body: StepsIn, ctx: CampaignsWrite) -> CampaignOut:
    return await campaign_svc.set_steps(ctx, campaign_id, body)


@router.post("/campaigns/{campaign_id}/preview", tags=["campaigns"])
async def preview(campaign_id: str, ctx: CampaignsWrite) -> PreviewOut:
    return await campaign_svc.preview(ctx, campaign_id)


@router.post("/campaigns/{campaign_id}/personal-lines", tags=["campaigns"], dependencies=[Idem])
async def personal_line(campaign_id: str, body: PersonalLineIn, ctx: CampaignsWrite) -> CampaignOut:
    return await campaign_svc.set_personal_line(ctx, campaign_id, body)


@router.post(
    "/campaigns/{campaign_id}/launch",
    status_code=status.HTTP_202_ACCEPTED,
    tags=["campaigns"],
    dependencies=[Idem],
)
async def launch(
    campaign_id: str, body: LaunchIn, ctx: CampaignsWrite, response: Response
) -> LaunchOut:
    out = await campaign_svc.launch(ctx, campaign_id, body)
    response.headers["Location"] = f"/v1/campaigns/{out.campaign_id}"
    return out


@router.post("/campaigns/{campaign_id}/pause", tags=["campaigns"], dependencies=[Idem])
async def pause(campaign_id: str, ctx: CampaignsWrite) -> CampaignOut:
    c = await campaign_svc.load(ctx, campaign_id, for_update=True)
    await lifecycle.pause(ctx.services, ctx.session, ctx.org_id, c, PauseReason.MANUAL)
    audit(ctx.session, ctx.org_id, ctx.user_id, "campaign.paused", campaign_id)
    return await campaign_svc.to_out(ctx.session, c)


@router.post("/campaigns/{campaign_id}/resume", tags=["campaigns"], dependencies=[Idem])
async def resume(campaign_id: str, ctx: CampaignsWrite) -> CampaignOut:
    c = await campaign_svc.load(ctx, campaign_id, for_update=True)
    await lifecycle.resume(ctx.services, ctx.session, ctx.org_id, c, admin=is_admin(ctx.role))
    audit(ctx.session, ctx.org_id, ctx.user_id, "campaign.resumed", campaign_id)
    return await campaign_svc.to_out(ctx.session, c)


@router.post("/campaigns/{campaign_id}/cancel", tags=["campaigns"], dependencies=[Idem])
async def cancel(campaign_id: str, ctx: CampaignsWrite) -> CampaignOut:
    c = await campaign_svc.load(ctx, campaign_id, for_update=True)
    await lifecycle.cancel(ctx.services, ctx.session, ctx.org_id, c)
    audit(ctx.session, ctx.org_id, ctx.user_id, "campaign.cancelled", campaign_id)
    return await campaign_svc.to_out(ctx.session, c)


@router.post(
    "/campaigns/{campaign_id}/clone",
    status_code=status.HTTP_201_CREATED,
    tags=["campaigns"],
    dependencies=[Idem],
)
async def clone(campaign_id: str, ctx: CampaignsWrite) -> CampaignOut:
    return await campaign_svc.clone(ctx, campaign_id)


@router.get("/campaigns/{campaign_id}/enrollments", tags=["campaigns"])
async def enrollments(
    campaign_id: str,
    ctx: CampaignsRead,
    state: str | None = None,
    limit: Limit_ = 50,
    cursor: str | None = None,
) -> Page[EnrollmentOut]:
    return await campaign_svc.enrollments(ctx, campaign_id, state, limit, cursor)


@router.delete(
    "/campaigns/{campaign_id}/enrollments/{talent_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["campaigns"],
)
async def remove_enrollment(campaign_id: str, talent_id: str, ctx: CampaignsWrite) -> None:
    await campaign_svc.remove_enrollment(ctx, campaign_id, talent_id)


@router.get("/campaigns/{campaign_id}/stats", tags=["campaigns"])
async def stats(campaign_id: str, ctx: CampaignsRead) -> CampaignStats:
    return await campaign_svc.stats(ctx, campaign_id)


@router.get("/templates", tags=["campaigns"])
async def templates(ctx: CampaignsRead) -> list[TemplateOut]:
    return await senders_svc.list_templates(ctx)


@router.post(
    "/templates", status_code=status.HTTP_201_CREATED, tags=["campaigns"], dependencies=[Idem]
)
async def create_template(body: TemplateIn, ctx: CampaignsWrite) -> TemplateOut:
    return await senders_svc.create_template(ctx, body)


@router.patch("/templates/{template_id}", tags=["campaigns"])
async def patch_template(
    template_id: str,
    body: TemplatePatch,
    ctx: CampaignsWrite,
    response: Response,
    if_match: IfMatch,
) -> TemplateOut:
    out = await senders_svc.patch_template(ctx, template_id, body, if_match)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.post("/templates/{template_id}/lint", tags=["campaigns"])
async def lint_template(template_id: str, ctx: CampaignsWrite) -> TemplateOut:
    return await senders_svc.lint_template(ctx, template_id)


@router.get("/senders", tags=["campaigns"])
async def senders(ctx: CampaignsRead) -> list[SenderOut]:
    return await senders_svc.list_senders(ctx)


@router.post(
    "/senders", status_code=status.HTTP_201_CREATED, tags=["campaigns"], dependencies=[Idem]
)
async def create_sender(body: SenderIn, ctx: CampaignsWrite) -> SenderOut:
    return await senders_svc.create_sender(ctx, body)


@router.get("/senders/connections", tags=["campaigns"])
async def sender_connections(ctx: CampaignsRead) -> list[MailboxConnection]:
    return await senders_svc.my_connections(ctx)


@router.patch("/senders/{sender_id}", tags=["campaigns"])
async def patch_sender(
    sender_id: str,
    body: SenderPatch,
    ctx: CampaignsWrite,
    response: Response,
    if_match: IfMatch,
) -> SenderOut:
    out = await senders_svc.patch_sender(ctx, sender_id, body, if_match)
    response.headers["ETag"] = etag_for(out.version)
    return out


@router.get("/senders/{sender_id}/health", tags=["campaigns"])
async def sender_health(sender_id: str, ctx: CampaignsRead) -> SenderHealthOut:
    return await senders_svc.sender_health(ctx, sender_id)


@router.get("/inbox", tags=["inbox"])
async def inbox(
    ctx: InboxRead,
    class_: Annotated[
        Literal[
            "interested",
            "not_now",
            "not_interested",
            "unsubscribe",
            "auto_reply",
            "other",
            "needs_review",
        ]
        | None,
        Query(alias="class"),
    ] = None,
    campaign_id: str | None = None,
    assignee: str | None = None,
    limit: Limit_ = 30,
    cursor: str | None = None,
    handled: bool | None = None,
    count_only: Annotated[
        bool,
        Query(
            description="Return only the filtered total without reply bodies. Pagination is ignored."
        ),
    ] = False,
) -> Page[ReplyOut]:
    return await inbox_svc.list_replies(
        ctx,
        klass=class_,
        campaign_id=campaign_id,
        assignee=assignee,
        limit=limit,
        cursor=cursor,
        handled=handled,
        count_only=count_only,
    )


@router.get("/inbox/{reply_id}", tags=["inbox"])
async def reply(reply_id: str, ctx: InboxRead) -> ReplyThread:
    return await inbox_svc.thread(ctx, reply_id)


@router.post("/inbox/{reply_id}/classify", tags=["inbox"], dependencies=[Idem])
async def classify(reply_id: str, body: ClassifyIn, ctx: InboxWrite) -> ReplyOut:
    return await inbox_svc.reclassify(ctx, reply_id, body)


@router.post("/inbox/{reply_id}/confirm-return", tags=["inbox"], dependencies=[Idem])
async def confirm_return(reply_id: str, body: ConfirmReturn, ctx: InboxWrite) -> ConfirmReturn:
    """Confirm an auto-reply's return date on the person's existing active sequence."""
    return await inbox_svc.confirm_return(ctx, reply_id, body)


@router.post("/inbox/{reply_id}/assign", tags=["inbox"], dependencies=[Idem])
async def assign(reply_id: str, body: AssignIn, ctx: InboxWrite) -> ReplyOut:
    return await inbox_svc.assign(ctx, reply_id, body.assignee_id)


@router.get("/approvals", tags=["approvals"])
async def approvals(
    ctx: Member,
    status_: Annotated[
        Literal["pending", "approved", "rejected", "changes_requested"] | None,
        Query(alias="status"),
    ] = None,
) -> list[ApprovalOut]:
    return await admin_svc.approvals(ctx, status_)


@router.post("/approvals/{approval_id}/decision", tags=["approvals"], dependencies=[Idem])
async def decide(approval_id: str, body: ApprovalDecisionIn, ctx: Member) -> dict[str, Any]:
    return await admin_svc.decide_approval(ctx, approval_id, body.decision, body.note)


@router.get("/missions", tags=["missions"])
async def missions(
    ctx: MissionsRead,
    status_: Annotated[str | None, Query(alias="status")] = None,
    limit: Limit_ = 20,
    cursor: str | None = None,
) -> Page[MissionOut]:
    return await missions_svc.list_missions(ctx, status_, limit, cursor)


@router.post(
    "/missions", status_code=status.HTTP_201_CREATED, tags=["missions"], dependencies=[Idem]
)
async def create_mission(body: MissionIn, ctx: MissionsWrite) -> MissionOut:
    return await missions_svc.create(ctx, body)


@router.get("/missions/{mission_id}", tags=["missions"])
async def mission(mission_id: str, ctx: MissionsRead, response: Response) -> MissionOut:
    m = await missions_svc.load(ctx, mission_id)
    response.headers["ETag"] = etag_for(m.version)
    return await missions_svc.to_out(ctx, m)


@router.post("/missions/{mission_id}/brief/confirm", tags=["missions"], dependencies=[Idem])
async def confirm(mission_id: str, body: BriefConfirmIn, ctx: MissionsWrite) -> MissionOut:
    return await missions_svc.confirm_brief(ctx, mission_id, body)


@router.post("/missions/{mission_id}/cancel", tags=["missions"], dependencies=[Idem])
async def cancel_mission(mission_id: str, ctx: MissionsWrite) -> MissionOut:
    return await missions_svc.cancel(ctx, mission_id)


@router.get("/missions/{mission_id}/shortlist", tags=["missions"])
async def shortlist(
    mission_id: str,
    ctx: MissionsRead,
    decision: Literal["pending", "approved", "edited", "discarded"] | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: str | None = None,
) -> Page[ShortlistItemOut]:
    return await missions_svc.shortlist(ctx, mission_id, decision, limit, cursor)


@router.post(
    "/missions/{mission_id}/shortlist/{item_id}/compare",
    tags=["missions"],
    summary="Compare visible evidence against alternative criteria without changing the mission",
)
async def compare_match(
    mission_id: str, item_id: str, body: MatchReviewIn, ctx: MissionsRead
) -> MatchReview:
    ctx.require_person()
    mission = await missions_svc.load(ctx, mission_id)
    return await match_review.compare(ctx, mission, item_id, body)


@router.post(
    "/missions/{mission_id}/shortlist/{item_id}/decision", tags=["missions"], dependencies=[Idem]
)
async def decision(
    mission_id: str, item_id: str, body: DecisionIn, ctx: MissionsWrite
) -> ShortlistItemOut:
    return await missions_svc.decide(ctx, mission_id, item_id, body)


@router.post(
    "/missions/{mission_id}/shortlist/bulk-decision", tags=["missions"], dependencies=[Idem]
)
async def bulk_decision(
    mission_id: str, body: BulkDecisionIn, ctx: MissionsWrite
) -> dict[str, int]:
    return await missions_svc.bulk_decide(ctx, mission_id, body)


@router.post(
    "/missions/{mission_id}/campaign",
    status_code=status.HTTP_201_CREATED,
    tags=["missions"],
    dependencies=[Idem],
)
async def mission_campaign(mission_id: str, ctx: CampaignsWrite) -> CampaignOut:
    return await missions_svc.campaign_from(ctx, mission_id)


@router.get("/mission-templates", tags=["missions"])
async def mission_templates(ctx: MissionsRead) -> list[MissionTemplateOut]:
    return await missions_svc.list_templates(ctx)


@router.post(
    "/mission-templates",
    status_code=status.HTTP_201_CREATED,
    tags=["missions"],
    dependencies=[Idem],
)
async def create_mission_template(
    body: MissionTemplateIn, ctx: MissionsWrite
) -> MissionTemplateOut:
    return await missions_svc.create_template(ctx, body)

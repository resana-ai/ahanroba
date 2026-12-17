"""Workspace reservations last as long as their queued or active campaign steps."""

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.db import one_at_a_time
from ahanroba_api.domain.enums import CampaignStatus, Channel, EnrollmentState
from ahanroba_api.models import Campaign, CampaignStep, Enrollment, OutboundMessage
from ahanroba_api.services.core import entitlement, now
from ahanroba_common.errors import Problem

BOOKED = (CampaignStatus.RUNNING, CampaignStatus.PENDING_APPROVAL)


async def pending_emails(
    session: AsyncSession,
    org_id: str,
    *,
    except_campaign: str | None = None,
    include_campaign: str | None = None,
) -> int:
    """Allow for every unsent email step, including a campaign awaiting approval."""
    statuses: ColumnElement[bool] = Campaign.status.in_(BOOKED)
    if include_campaign is not None:
        statuses = statuses | (Campaign.id == include_campaign)
    query = (
        select(func.count())
        .select_from(Enrollment)
        .join(Campaign, Campaign.id == Enrollment.campaign_id)
        .join(CampaignStep, CampaignStep.campaign_id == Campaign.id)
        .where(
            Enrollment.tenant_id == org_id,
            Campaign.tenant_id == org_id,
            CampaignStep.tenant_id == org_id,
            Enrollment.state.in_((EnrollmentState.QUEUED, EnrollmentState.ACTIVE)),
            statuses,
            CampaignStep.channel == Channel.EMAIL,
            ~select(OutboundMessage.id)
            .where(
                OutboundMessage.tenant_id == org_id,
                OutboundMessage.kind == "campaign",
                OutboundMessage.enrollment_id == Enrollment.id,
                OutboundMessage.channel == "email",
                OutboundMessage.step == CampaignStep.order,
            )
            .exists(),
        )
    )
    if except_campaign is not None:
        query = query.where(Campaign.id != except_campaign)
    return int(await session.scalar(query) or 0)


async def check_capacity(
    services: Services,
    session: AsyncSession,
    org_id: str,
    campaign_id: str,
    *,
    planned: int | None = None,
) -> None:
    """Recheck on approval and resume as the last slot or paid term can have changed."""
    await one_at_a_time(session, f"ahanroba-campaigns:{org_id}")
    active_limit = await entitlement(services, org_id, "ahanroba:active_campaigns")
    active = await session.scalar(
        select(func.count())
        .select_from(Campaign)
        .where(
            Campaign.tenant_id == org_id, Campaign.status.in_(BOOKED), Campaign.id != campaign_id
        )
    )
    if int(active or 0) >= active_limit:
        raise Problem(
            402,
            "quota-exceeded",
            detail=f"At most {active_limit} campaigns can run at the same time",
        )
    if planned == 0:
        return
    if planned is not None:
        reserved = planned + await pending_emails(session, org_id, except_campaign=campaign_id)
    else:
        reserved = await pending_emails(session, org_id, include_campaign=campaign_id)
    if not reserved:
        return
    month = now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    sent = await session.scalar(
        select(func.count())
        .select_from(OutboundMessage)
        .where(
            OutboundMessage.tenant_id == org_id,
            OutboundMessage.channel == "email",
            OutboundMessage.kind == "campaign",
            OutboundMessage.at >= month,
        )
    )
    quota = await entitlement(services, org_id, "ahanroba:campaign_emails_per_month")
    if reserved + int(sent or 0) > quota:
        raise Problem(
            402,
            "quota-exceeded",
            detail="Campaign emails already sent or reserved would exceed this month's quota.",
        )

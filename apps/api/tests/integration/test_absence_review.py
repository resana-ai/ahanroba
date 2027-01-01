"""A return date may move an enrollment once, or wait for the inbox reviewer."""

from datetime import UTC, datetime, time
from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.campaigns import replies
from ahanroba_api.db import tenant_session
from ahanroba_api.models import Campaign, ContactPreference, Enrollment, Reply, Task
from ahanroba_common.ids import new_id
from ahanroba_common.jalali import from_jalali

from .test_every_tool import app as app
from .test_every_tool import world

ORG = "org_absence_review"
pytestmark = [pytest.mark.integration, pytest.mark.anyio]
NAMED = "از ۷ آبان ۱۴۰۸ به دفتر بازمی‌گردم."


@pytest.mark.parametrize(
    ("kind", "body", "jalali", "review"),
    [
        ("auto_reply", NAMED, None, False),
        ("auto_reply", "I am away for a few days.", "1408/08/31", True),
        ("auto_reply", "تا ۳۰ اسفند ۱۴۰۴ در مرخصی هستم.", None, True),
        ("reply", NAMED, "1408/08/08", True),
        ("reply", NAMED, "1408/08/07", False),
    ],
)
async def test_inbox_review_and_resume_on_exact_return_only(
    app: FastAPI,
    sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
    body: str,
    jalali: str | None,
    review: bool,
) -> None:
    monkeypatch.setattr(replies, "now", lambda: datetime(2029, 10, 10, 9, tzinfo=UTC))
    services = app.state.services
    fields = {"class": "auto_reply", "confidence": 0.95, "return_date_jalali": jalali}
    chat = AsyncMock(return_value=(fields, {}))
    resume = AsyncMock()
    stop = AsyncMock()
    monkeypatch.setattr(services.platform, "get_message", AsyncMock(return_value={"text": body}))
    monkeypatch.setattr(services.platform, "chat_json", chat)
    monkeypatch.setattr(services.platform, "resume_enrollment", resume)
    monkeypatch.setattr(services.platform, "stop_enrollment", stop)
    record = await world(sessions, "pause_campaign", org=ORG)
    enrollment = new_id("enr")
    sequence, recipient = new_id("seq"), new_id("enr")
    event = {"message_id": new_id("msg"), "enrollment_ref": enrollment, "kind": kind}
    async with tenant_session(sessions, ORG) as db:
        campaign = await db.get_one(Campaign, record["campaign_id"])
        campaign.core_sequence_id = sequence
        db.add(
            Enrollment(
                id=enrollment,
                tenant_id=ORG,
                talent_id=record["talent_id"],
                campaign_id=campaign.id,
                channel="email",
                state="active",
                core_enrollment_id=recipient,
            )
        )
    async with tenant_session(sessions, ORG) as db:
        reply = await replies.handle_inbound(services, db, ORG, event)
        assert reply is not None
        reply_id = reply.id
    async with tenant_session(sessions, ORG) as db:
        assert await replies.handle_inbound(services, db, ORG, event) is None
        stored = await db.get_one(Reply, reply_id)
        assert stored.class_ == "auto_reply"
        assert stored.needs_review is review
        assert stored.classifier_source == ("header" if kind == "auto_reply" else "model")
        assert (await db.get_one(Enrollment, enrollment)).state == "active"
        assert await db.scalar(select(Task.id).where(Task.source_ref == reply_id)) is None
    stop.assert_not_awaited()
    if review:
        resume.assert_not_awaited()
    else:
        due = datetime.combine(from_jalali(1408, 8, 7), time(9), UTC)
        resume.assert_awaited_once_with(sequence, recipient, due.isoformat(), org_id=ORG)
    if kind == "auto_reply" and jalali is None:
        chat.assert_not_awaited()
    else:
        chat.assert_awaited_once()


async def test_explicit_opt_out_wins_over_header_and_named_date(
    app: FastAPI,
    sessions: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    services = app.state.services
    message = AsyncMock(return_value={"text": f"{NAMED} لطفاً دیگر پیام ندهید."})
    chat = AsyncMock()
    monkeypatch.setattr(services.platform, "get_message", message)
    monkeypatch.setattr(services.platform, "chat_json", chat)
    record = await world(sessions, "list_campaigns", org=ORG)
    talent = record["talent_id"]
    event = {"message_id": new_id("msg"), "ref": talent, "kind": "auto_reply"}
    async with tenant_session(sessions, ORG) as db:
        reply = await replies.handle_inbound(services, db, ORG, event)
        assert reply is not None
        assert reply.class_ == "unsubscribe"
        assert reply.classifier_source == "rule"
    async with tenant_session(sessions, ORG) as db:
        preference = await db.scalar(
            select(ContactPreference).where(
                ContactPreference.talent_id == talent,
                ContactPreference.channel.is_(None),
            )
        )
        assert preference is not None
        assert preference.state == "opted_out"
    chat.assert_not_awaited()

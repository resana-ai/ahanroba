"""Core's data requests name a person by the contacts they proved are theirs. Every company that
keeps the person answers together: an access request returns the records, a deletion erases them."""

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.events.consumers import handle
from ahanroba_api.events.outbox import ANSWERS, answers_once
from ahanroba_api.models import OutboxEvent, TalentRecord
from ahanroba_common.events import CloudEvent
from ahanroba_common.ids import new_id
from ahanroba_common.platform import CoreUnavailable

from .test_kadr_status import FakeKadr, rows, sent, stack

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

SUBJECT = {"emails": ["sara.rezaei@candidate.test"], "phones": [], "user_id": "usr_sara"}


class Core:
    def __init__(self) -> None:
        self.answers: list[tuple[str, dict[str, Any]]] = []
        self.down = False

    async def dsr_result(self, dsr_id: str, result: dict[str, Any]) -> None:
        if self.down:
            raise CoreUnavailable("dsr")
        self.answers.append((dsr_id, result))

    async def suppress(self, *_: Any) -> None:
        return None


def services(sessions: async_sessionmaker[AsyncSession], core: Core) -> Any:
    return SimpleNamespace(**(vars(stack()) | {"sessionmaker": sessions, "platform": core}))


async def ask(service: Any, dsr_id: str, kind: str, subject: dict[str, Any] = SUBJECT) -> None:
    event = CloudEvent(
        id=new_id("evt"),
        time=datetime.now(UTC),
        source="resana-core",
        type="core.dsr.requested",
        data={"dsr_id": dsr_id, "kind": kind, "subject": subject, "products": ["ahanroba"]},
    )
    assert await handle(service, "core.dsr", event)
    assert await answers_once(service) is not service.platform.down


async def test_a_person_gets_their_records_and_then_has_them_erased(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    fake = FakeKadr()
    for org in ("org_dsr_1", "org_dsr_2"):
        await sent(sessions, org, fake)
    core = Core()
    service = services(sessions, core)

    await ask(service, "dsrr_1", "access")
    [(dsr_id, answer)] = core.answers
    assert (dsr_id, answer["status"]) == ("dsrr_1", "completed")
    assert answer["summary"]["companies"] >= 2
    kept = {bundle["tenant"]: bundle["records"] for bundle in answer["summary"]["data"]}
    assert kept["org_dsr_1"][0]["contacts"][0]["value"] == "sara.rezaei@candidate.test"
    assert len(await rows(sessions, "org_dsr_1", TalentRecord)) == 1

    await ask(service, "dsrr_2", "delete")
    assert len(core.answers) == 2
    assert core.answers[1][1]["summary"]["matched"] >= 2
    for org in ("org_dsr_1", "org_dsr_2"):
        assert await rows(sessions, org, TalentRecord) == []


async def test_nobody_else_is_touched(sessions: async_sessionmaker[AsyncSession]) -> None:
    await sent(sessions, "org_dsr_3", FakeKadr())
    core = Core()
    await ask(
        services(sessions, core),
        "dsrr_3",
        "delete",
        {"emails": ["somebody.else@candidate.test"], "phones": []},
    )
    assert core.answers[0][1]["summary"]["matched"] == 0
    assert len(await rows(sessions, "org_dsr_3", TalentRecord)) == 1


async def test_an_answer_waits_until_core_is_back(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await sent(sessions, "org_dsr_4", FakeKadr())
    core = Core()
    core.down = True
    service = services(sessions, core)
    await ask(service, "dsrr_4", "delete")
    assert await rows(sessions, "org_dsr_4", TalentRecord) == []
    assert core.answers == []

    core.down = False
    assert await answers_once(service)
    assert await answers_once(service)
    assert [dsr_id for dsr_id, _ in core.answers] == ["dsrr_4"]


async def test_the_copy_is_kept_until_it_is_sent_and_then_removed(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await sent(sessions, "org_dsr_5", FakeKadr())
    core = Core()
    core.down = True
    service = services(sessions, core)
    await ask(service, "dsrr_5", "access")

    async def stored() -> OutboxEvent:
        async with sessions() as session:
            query = select(OutboxEvent).where(
                OutboxEvent.topic == ANSWERS, OutboxEvent.key == "dsrr_5"
            )
            return (await session.scalars(query)).one()

    assert b"sara.rezaei@candidate.test" in (await stored()).payload
    core.down = False
    assert await answers_once(service)
    assert "sara.rezaei@candidate.test" in str(core.answers[0][1]["summary"]["data"])
    kept = await stored()
    assert kept.payload == b""
    assert kept.published_at is not None


async def test_a_wrong_receipt_or_different_product_cannot_remove_an_existing_person(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    org = "org_bad_receipt"
    talent_id = await sent(sessions, org, FakeKadr())
    core = Core()
    service = services(sessions, core)
    event = CloudEvent(
        id=new_id("evt"),
        time=datetime.now(UTC),
        source="resana-core",
        type="core.dsr.requested",
        data={"dsr_id": "bad/id", "kind": "delete", "subject": SUBJECT, "products": ["ahanroba"]},
    )
    with pytest.raises(ValueError, match="request identifier"):
        await handle(service, "core.dsr", event)
    for products in ([], ["another"]):
        elsewhere = event.model_copy(
            update={
                "id": new_id("evt"),
                "data": {
                    **event.data,
                    "dsr_id": "dsrr_other",
                    "products": products,
                },
            }
        )
        assert await handle(service, "core.dsr", elsewhere)
    async with sessions() as db:
        assert (
            await db.scalar(
                select(OutboxEvent.key).where(
                    OutboxEvent.topic == ANSWERS, OutboxEvent.key.in_(("bad/id", "dsrr_other"))
                )
            )
            is None
        )
    assert await answers_once(service)
    assert core.answers == []
    [untouched] = await rows(sessions, org, TalentRecord)
    assert untouched.id == talent_id
    corrected = event.model_copy(update={"data": {**event.data, "dsr_id": "dsrr_verified"}})
    assert await handle(service, "core.dsr", corrected)
    assert await answers_once(service)
    assert core.answers[0][0] == "dsrr_verified"
    assert not await rows(sessions, org, TalentRecord)

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator, FormatChecker
from pydantic import BaseModel

from ahanroba_common.events import (
    PUBLIC_EVENTS,
    SOURCE_AGENT,
    SOURCE_API,
    SOURCE_IMPORT,
    CampaignReplied,
    CloudEvent,
    PoolStageChanged,
    ShortlistReady,
    ShortlistSources,
    TalentImported,
    event_schema,
    make_event,
)
from ahanroba_common.ids import new_id

CONTRACTS = Path(__file__).resolve().parents[3] / "contracts" / "events"

SAMPLES: dict[str, tuple[BaseModel, str]] = {
    "ahanroba.talent.imported": (
        TalentImported(
            batch_id=new_id("imp"),
            tenant_id=new_id("org"),
            created=12,
            merged=3,
            failed=1,
            unknown_basis=2,
            source_type="spreadsheet",
        ),
        SOURCE_IMPORT,
    ),
    "ahanroba.shortlist.ready": (
        ShortlistReady(
            mission_id=new_id("msn"),
            tenant_id=new_id("org"),
            items_count=25,
            sources=ShortlistSources(own=20, network=5),
            status="shortlist_ready",
            approval_request_id=None,
        ),
        SOURCE_AGENT,
    ),
    "ahanroba.campaign.replied": (
        CampaignReplied(
            campaign_id=new_id("cmp"),
            enrollment_id=new_id("enr"),
            talent_id=new_id("tal"),
            channel="email",
            reply_class="interested",
            replied_at=datetime.now(UTC),
        ),
        SOURCE_API,
    ),
    "ahanroba.pool.stage_changed": (
        PoolStageChanged(
            pool_id=new_id("pool"),
            tenant_id=new_id("org"),
            talent_ref=new_id("tal"),
            from_stage="contacted",
            to_stage="interested",
            changed_by=None,
            reason="reply:interested",
            changed_at=datetime.now(UTC),
        ),
        SOURCE_API,
    ),
}


def _wire(type_: str) -> dict[str, Any]:
    data, source = SAMPLES[type_]
    event = make_event(type_, data, source=source, subject="x", tenant_id=new_id("org"))
    wire: dict[str, Any] = json.loads(event.to_bytes())
    return wire


@pytest.mark.parametrize("type_", sorted(PUBLIC_EVENTS))
def test_published_events_match_their_schema(type_: str) -> None:
    validator = Draft202012Validator(event_schema(type_), format_checker=FormatChecker())
    wire = _wire(type_)
    assert list(validator.iter_errors(wire)) == []
    assert CloudEvent.from_bytes(json.dumps(wire).encode()).type == type_


@pytest.mark.parametrize("type_", sorted(PUBLIC_EVENTS))
def test_schema_rejects_a_wrong_payload(type_: str) -> None:
    validator = Draft202012Validator(event_schema(type_))
    wire = _wire(type_)
    wire["data"] = {}
    assert list(validator.iter_errors(wire))


@pytest.mark.parametrize("type_", sorted(PUBLIC_EVENTS))
def test_committed_contracts_are_current(type_: str) -> None:
    committed = json.loads((CONTRACTS / f"{type_}.json").read_text(encoding="utf-8"))
    assert committed == event_schema(type_)

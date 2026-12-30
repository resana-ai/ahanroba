import re
from typing import Annotated, Literal

from pydantic import ConfigDict, Field, field_validator

from ahanroba_api.schemas.common import Schema, StoredText
from ahanroba_common.errors import Problem
from ahanroba_common.jsontypes import json_int
from ahanroba_common.pagination import decode_time_cursor, encode_cursor


class ComplianceQueueSearchIn(Schema):
    model_config = ConfigDict(extra="forbid")

    queue: Literal["unknown", "retention", "dsr"]
    q: StoredText = Field(default="", max_length=100)
    offset: Annotated[int, Field(ge=0, le=2_147_483_647), json_int] = 0
    limit: Annotated[int, Field(ge=1, le=101), json_int] = 26


class FollowUpSearchIn(Schema):
    model_config = ConfigDict(extra="forbid")

    queue: Literal["late", "today", "renew", "blocked"]
    q: StoredText = Field(default="", max_length=100)
    # encode_cursor produces unpadded base64url of ["<timestamp>", "<id>"].
    cursor: str | None = Field(
        default=None,
        min_length=46,
        max_length=512,
        pattern=r"^WyI[A-Za-z0-9_-]+$",
        description="Pass the previous page's next_cursor unchanged, or null for the first page.",
    )
    limit: Annotated[int, Field(ge=1, le=100), json_int] = 100

    @field_validator("cursor")
    @classmethod
    def _page_boundary(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            timestamp, record_id = decode_time_cursor(value)
        except Problem as exc:
            raise ValueError("Invalid cursor") from exc
        if (
            timestamp.tzinfo is None
            or not re.fullmatch(r"[A-Za-z0-9_-]+", record_id)
            or encode_cursor(timestamp, record_id) != value
        ):
            raise ValueError("Invalid cursor")
        return value

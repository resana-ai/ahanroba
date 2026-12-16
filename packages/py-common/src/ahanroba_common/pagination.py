import base64
import binascii
import json
from datetime import datetime
from typing import Any

from pydantic import BaseModel

from ahanroba_common.errors import Problem


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None = None
    total: int | None = None


def encode_cursor(*parts: Any) -> str:
    raw = json.dumps([p.isoformat() if isinstance(p, datetime) else p for p in parts]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def decode_cursor(cursor: str) -> list[Any]:
    try:
        value = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
    except (ValueError, binascii.Error) as exc:
        raise Problem(422, "invalid-cursor", "Invalid cursor") from exc
    if not isinstance(value, list):
        raise Problem(422, "invalid-cursor", "Invalid cursor")
    return value


def decode_time_cursor(cursor: str) -> tuple[datetime, str]:
    parts = decode_cursor(cursor)
    try:
        return (datetime.fromisoformat(parts[0]), str(parts[1]))
    except (IndexError, ValueError, TypeError) as exc:
        raise Problem(422, "invalid-cursor", "Invalid cursor") from exc

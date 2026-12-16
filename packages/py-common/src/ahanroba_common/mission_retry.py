"""Automatic retries are only for temporary dependency failures."""

from datetime import timedelta
from typing import Literal

RETRY_AFTER = timedelta(minutes=5)
RETRY_REASONS = frozenset(
    {
        "ai_unavailable",
        "matching_unavailable",
        "search_unavailable",
        "core_unavailable",
        "core_error_429",
        *(f"core_error_{code}" for code in range(500, 600)),
    }
)


def resumable(reason: object) -> bool:
    return isinstance(reason, str) and reason in RETRY_REASONS


def confirmed(preview: object) -> bool:
    if not isinstance(preview, dict):
        return False
    return all(
        isinstance(value, str) and value.strip()
        for value in (preview.get("confirmed_at"), preview.get("confirmed_by"))
    )


def retry_mode(reason: object, preview: object) -> Literal["plan", "run", "review"]:
    if not resumable(reason):
        return "review"
    if preview is None:
        return "plan"
    return "run" if confirmed(preview) else "review"

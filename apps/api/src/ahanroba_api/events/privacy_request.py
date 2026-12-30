import re
from typing import Any

from ahanroba_common.events import SOURCE_CORE, CloudEvent, Topics
from ahanroba_common.ids import is_valid_id
from ahanroba_common.paths import segment


def includes_ahanroba(data: dict[str, Any]) -> bool:
    if data.get("product", "ahanroba") != "ahanroba":
        return False
    if "products" in data:
        products = data["products"]
        if (
            not isinstance(products, list)
            or "ahanroba" not in products
            or not all(isinstance(item, str) and item.strip() for item in products)
        ):
            return False
    return True


def bundled_request(topic: str, event: CloudEvent) -> tuple[str, str]:
    """Bundled Core identifies one verified address by its keyed digest, never its text."""
    data = event.data
    receipt = data.get("dsr_id")
    if (
        topic != Topics.CORE_DSR
        or event.type != "core.dsr.requested"
        or event.source != SOURCE_CORE
        or event.tenantid is not None
        or set(data) - {"dsr_id", "kind", "contact_hashes", "resana_user_id", "profile_id"}
        or not isinstance(receipt, str)
        or event.subject != receipt
        or segment(receipt) is None
        or not is_valid_id(receipt, "dsr")
        or data.get("kind") not in ("export", "delete")
    ):
        raise ValueError("Invalid bundled data request")
    for field, prefix in (("resana_user_id", "usr"), ("profile_id", "prf")):
        value = data.get(field)
        if value is not None and (
            not isinstance(value, str) or not is_valid_id(value, prefix) or segment(value) is None
        ):
            raise ValueError("Invalid bundled data request subject")
    match data.get("contact_hashes"):
        case [str(digest)] if re.fullmatch("[0-9a-f]{64}", digest):
            return receipt, digest
        case _:
            raise ValueError("Invalid bundled data request contacts")


def request_id(data: dict[str, Any]) -> str | None:
    if not includes_ahanroba(data):
        return None
    if "contact_hashes" in data:
        raise ValueError("Ambiguous data request subject")
    receipt = data.get("dsr_id")
    if not isinstance(receipt, str) or len(receipt) > 64 or segment(receipt) is None:
        raise ValueError("Invalid data request identifier")
    if data.get("kind") not in ("access", "delete"):
        raise ValueError("Invalid data request kind")
    match data.get("subject"):
        case dict() as subject:
            user = subject.get("user_id")
        case _:
            raise ValueError("Invalid data request subject")
    if user is not None and (not isinstance(user, str) or segment(user) is None or len(user) > 80):
        raise ValueError("Invalid data request user")
    for field in ("emails", "phones"):
        values = subject.get(field, [])
        if not isinstance(values, list) or not all(
            isinstance(value, str) and value.strip() for value in values
        ):
            raise ValueError("Invalid data request contacts")
    return receipt

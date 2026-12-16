import base64
import re
import uuid
from typing import Annotated

from pydantic import StringConstraints

_CROCKFORD = str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ234567", "0123456789ABCDEFGHJKMNPQRSTVWXYZ")
_ID_RE = re.compile("^[a-z]{2,6}_[0-9A-HJKMNP-TV-Z]{26}$")
ID_PATTERN = _ID_RE.pattern
Ref = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
PREFIXES = {
    "talent": "tal",
    "contact_point": "cp",
    "provenance": "prv",
    "import": "imp",
    "import_file": "imf",
    "merge_suggestion": "ms",
    "pool": "pool",
    "campaign": "cmp",
    "campaign_step": "stp",
    "enrollment": "enr",
    "reply": "rep",
    "network_request": "ncr",
    "mission": "mis",
    "shortlist_item": "sli",
    "sender": "snd",
    "template": "tpl",
    "task": "task",
    "tag": "tag",
    "note": "note",
    "timeline": "tle",
    "saved_search": "ss",
    "view": "view",
    "off_limits": "olt",
    "export": "exp",
    "dsr": "dsr",
    "event": "evt",
    "search": "srch",
    "message": "msg",
    "preference": "cpf",
    "audit": "aud",
    "mission_template": "mtp",
    "webhook": "whk",
    "webhook_delivery": "whd",
}


def new_id(prefix: str) -> str:
    raw = base64.b32encode(uuid.uuid7().bytes).decode().rstrip("=")
    return f"{prefix}_{raw.translate(_CROCKFORD)}"


def is_valid_id(value: str, prefix: str | None = None) -> bool:
    if not _ID_RE.match(value):
        return False
    return prefix is None or value.startswith(f"{prefix}_")

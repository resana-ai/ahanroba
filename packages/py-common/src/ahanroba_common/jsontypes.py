import re
from datetime import date, datetime
from typing import Annotated

from pydantic import BeforeValidator
from pydantic_core import PydanticCustomError

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}")


def _json_integer(value: object) -> object:
    if isinstance(value, bool | str) or (isinstance(value, float) and not value.is_integer()):
        raise PydanticCustomError("int_type", "Input should be a valid integer")
    if isinstance(value, float):
        return int(value)
    return value


def _iso_only(value: object) -> object:
    if isinstance(value, datetime | date) or (isinstance(value, str) and _ISO_DATE.match(value)):
        return value
    raise PydanticCustomError("date_type", "Input should be an ISO 8601 date")


json_int = BeforeValidator(_json_integer)
JsonInt = Annotated[int, json_int]
IsoDateTime = Annotated[datetime, BeforeValidator(_iso_only)]
IsoDate = Annotated[date, BeforeValidator(_iso_only)]


def extension_pattern(extensions: tuple[str, ...]) -> str:
    def fold(ext: str) -> str:
        return "".join(f"[{c.lower()}{c.upper()}]" if c.isalpha() else re.escape(c) for c in ext)

    return "^.*(" + "|".join(fold(ext) for ext in extensions) + ")$"

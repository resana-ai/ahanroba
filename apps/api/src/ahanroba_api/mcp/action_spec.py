"""Shared action metadata for registration and execution, independent of the HTTP routers."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    route: str
    kind: Literal["read", "write"]
    scope: str
    description: str
    keep: tuple[str, ...]
    page: str = ""
    undo: str = ""
    query: tuple[str, ...] = ()
    body: type[BaseModel] | None = None  # one of the shapes a route takes
    fixed: Mapping[str, Any] = field(default_factory=dict)
    version_in: str = ""  # the list that holds the version, where one record has no address

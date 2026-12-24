import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from jinja2 import Environment, StrictUndefined, select_autoescape
from jsonschema import Draft202012Validator

from ahanroba_common.jalali import to_jalali

_env = Environment(
    undefined=StrictUndefined,
    autoescape=select_autoescape(enabled_extensions=(), default_for_string=False),
    keep_trailing_newline=True,
)
_env.filters["tojson"] = lambda value: json.dumps(value, ensure_ascii=False, indent=2)


@dataclass(frozen=True, slots=True)
class Prompt:
    id: str
    version: str
    tier: Literal["fast", "smart"]
    temperature: float
    max_tokens: int
    system: str
    user: str
    schema: dict[str, Any]
    defaults: dict[str, Any] = field(default_factory=dict)

    def render(self, variables: dict[str, Any], locale: str) -> tuple[str, str]:
        today = datetime.now(UTC).date()
        jy, jm, jd = to_jalali(today)
        context = {
            **self.defaults,
            "today": today.isoformat(),
            "today_jalali": f"{jy:04d}/{jm:02d}/{jd:02d}",
            **variables,
            "locale": locale,
        }
        return _env.from_string(self.system).render(context), _env.from_string(self.user).render(
            context
        )

    def validate(self, value: Any) -> list[str]:
        validator = Draft202012Validator(self.schema)
        return [
            f"{'/'.join(map(str, e.absolute_path)) or '$'}: {e.message}"
            for e in validator.iter_errors(value)
        ]


class PromptRegistry:
    def __init__(self, root: Path) -> None:
        self.root = root
        self._prompts: dict[str, Prompt] = {}
        self.reload()

    def reload(self) -> None:
        loaded: dict[str, Prompt] = {}
        if self.root.exists():
            for path in sorted(self.root.rglob("*.yaml")):
                raw = yaml.safe_load(path.read_text(encoding="utf-8"))
                if not isinstance(raw, dict) or "id" not in raw:
                    continue
                Draft202012Validator.check_schema(raw["schema"])
                prompt = Prompt(
                    id=str(raw["id"]),
                    version=str(raw["version"]),
                    tier=raw.get("tier", "fast"),
                    temperature=float(raw.get("temperature", 0)),
                    max_tokens=int(raw.get("max_tokens", 1024)),
                    system=str(raw["system"]),
                    user=str(raw["user"]),
                    schema=dict(raw["schema"]),
                    defaults=dict(raw.get("defaults") or {}),
                )
                loaded[prompt.id] = prompt
        self._prompts = loaded

    def get(self, prompt_id: str) -> Prompt | None:
        return self._prompts.get(prompt_id)

    def ids(self) -> list[str]:
        return sorted(self._prompts)

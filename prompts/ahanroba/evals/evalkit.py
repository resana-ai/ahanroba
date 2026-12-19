import asyncio
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ahanroba_common.auth import ServiceTokenProvider
from ahanroba_common.platform import CoreError, CoreUnavailable, PlatformClient

HERE = Path(__file__).resolve().parent
RETRIES = 6


def golden(name: str) -> list[dict[str, Any]]:
    rows = [
        json.loads(line)
        for line in (HERE / "golden" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    limit = int(os.environ.get("AHANROBA_EVAL_LIMIT", "0"))
    return rows[:limit] if limit else rows


@dataclass
class Ai:
    core_url: str
    client_id: str
    client_secret: str
    runner: asyncio.Runner = field(default_factory=asyncio.Runner)
    calls: int = 0

    def __post_init__(self) -> None:
        tokens = ServiceTokenProvider(
            f"{self.core_url}/oauth/token", self.client_id, self.client_secret
        )
        self.client = PlatformClient(f"{self.core_url}/platform/v1", tokens, ai_timeout=120)

    def __call__(
        self, prompt: str, variables: dict[str, Any], locale: str = "en"
    ) -> dict[str, Any]:
        delay = 5.0
        for attempt in range(RETRIES):
            try:
                out, _ = self.runner.run(
                    self.client.chat_json(f"prompts/ahanroba/{prompt}", variables, locale=locale)
                )
                self.calls += 1
                return out
            except (CoreUnavailable, CoreError) as exc:
                if isinstance(exc, CoreError) and exc.status not in {429, 502, 503, 504}:
                    raise
                if attempt == RETRIES - 1:
                    raise
                time.sleep(delay)
                delay *= 2
        raise AssertionError("unreachable")

    def close(self) -> None:
        self.runner.close()


@dataclass
class Report:
    name: str
    rows: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, float] = field(default_factory=dict)

    def add(self, **row: Any) -> None:
        self.rows.append(row)

    def write(self) -> Path:
        folder = Path(os.environ.get("AHANROBA_EVAL_REPORTS", HERE / "reports"))
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{self.name}.json"
        path.write_text(
            json.dumps(
                {"prompt": self.name, "metrics": self.metrics, "cases": self.rows},
                ensure_ascii=False,
                indent=1,
            ),
            encoding="utf-8",
        )
        return path

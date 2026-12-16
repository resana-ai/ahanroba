import time
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from redis.asyncio import Redis

from ahanroba_common.errors import Problem
from ahanroba_common.spare import OwnStore, ask


@dataclass(frozen=True, slots=True)
class Limit:
    name: str
    limit: int
    window_s: int


_overrides: dict[str, Limit] = {}


def configure(overrides: Mapping[str, tuple[int, int]]) -> None:
    _overrides.clear()
    for name, (limit, window_s) in overrides.items():
        _overrides[name] = Limit(name, limit, window_s)


def effective(rule: Limit) -> Limit:
    return _overrides.get(rule.name, rule)


@dataclass(frozen=True, slots=True)
class LimitState:
    limit: int
    remaining: int
    reset_s: int

    def headers(self) -> dict[str, str]:
        return {
            "RateLimit-Limit": str(self.limit),
            "RateLimit-Remaining": str(max(self.remaining, 0)),
            "RateLimit-Reset": str(self.reset_s),
        }


async def hit(redis: Redis, rule: Limit, subject: str, cost: int = 1) -> LimitState:
    rule = effective(rule)
    now = int(time.time())
    window = now // rule.window_s
    key = f"rl:{rule.name}:{subject}:{window}"
    kept = rule.window_s + 5

    async def counted(store: Any) -> int:
        if isinstance(store, OwnStore):
            return await store.add(key, cost, kept)
        pipe = store.pipeline()
        pipe.incrby(key, cost)
        pipe.expire(key, kept)
        count, _ = await pipe.execute()
        return int(count)

    count = await ask(redis, counted)
    reset = (window + 1) * rule.window_s - now
    return LimitState(limit=rule.limit, remaining=rule.limit - int(count), reset_s=reset)


async def enforce(redis: Redis, rule: Limit, subject: str, cost: int = 1) -> LimitState:
    state = await hit(redis, rule, subject, cost)
    if state.remaining < 0:
        raise Problem(
            429,
            "rate-limited",
            headers={**state.headers(), "Retry-After": str(state.reset_s)},
            limit_name=rule.name,
        )
    return state

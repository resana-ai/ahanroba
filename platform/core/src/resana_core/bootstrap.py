import json
import os
from pathlib import Path
from typing import Any

import structlog
import yaml
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from resana_core.models import OAuthClient, Plan
from resana_core.security import hash_password, verify_password
from resana_core.settings import PACKAGE_DIR

log = structlog.get_logger()


class BootstrapError(Exception):
    pass


async def sync_plans(session: AsyncSession, path: Path | None = None) -> int:
    raw = (
        yaml.safe_load((path or PACKAGE_DIR / "data" / "plans.yaml").read_text(encoding="utf-8"))
        or []
    )
    for item in raw:
        plan = await session.get(Plan, item["id"])
        if plan is None:
            plan = Plan(id=item["id"])
            session.add(plan)
        plan.name = item["name"]
        plan.name_en = item["name_en"]
        plan.product = item["product"]
        plan.seat_price_irr = item.get("seat_price_irr")
        plan.seat_price_usd = item.get("seat_price_usd")
        plan.min_seats = int(item.get("min_seats", 1))
        plan.entitlements = dict(item.get("entitlements") or {})
        plan.public = bool(item.get("public", True))
    return len(raw)


def load_clients(path: Path) -> list[dict[str, Any]]:
    text = os.path.expandvars(path.read_text(encoding="utf-8"))
    if "${" in text:
        missing = sorted({part.split("}", 1)[0] for part in text.split("${")[1:]})
        raise BootstrapError(f"unset variables in {path.name}: {', '.join(missing)}")
    data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    if not isinstance(data, list):
        raise BootstrapError("clients file must contain a list")
    return data


async def sync_clients(session: AsyncSession, entries: list[dict[str, Any]]) -> int:
    for entry in entries:
        client_id = str(entry["client_id"])
        kind = str(entry.get("kind", "confidential"))
        secret: str | None = None
        if kind == "confidential":
            env_name = str(entry.get("secret_env") or "")
            secret = os.environ.get(env_name) if env_name else None
            if not secret:
                raise BootstrapError(
                    f"client {client_id} needs a secret in ${env_name or '<secret_env>'}"
                )
        client = await session.get(OAuthClient, client_id)
        if client is None:
            client = OAuthClient(client_id=client_id)
            session.add(client)
        client.name = str(entry.get("name") or client_id)
        client.kind = kind
        if secret is not None and not (
            client.secret_hash and verify_password(client.secret_hash, secret)
        ):
            client.secret_hash = hash_password(secret)
        if kind == "public":
            client.secret_hash = None
        client.redirect_uris = [str(u) for u in entry.get("redirect_uris") or []]
        client.post_logout_redirect_uris = [
            str(u) for u in entry.get("post_logout_redirect_uris") or []
        ]
        client.grant_types = [str(g) for g in entry.get("grant_types") or []]
        client.scopes = [str(s) for s in entry.get("scopes") or []]
        client.audience = [str(a) for a in entry.get("audience") or []]
    log.info("clients_synced", count=len(entries))
    return len(entries)


async def client_ids(session: AsyncSession) -> list[str]:
    return list((await session.scalars(select(OAuthClient.client_id))).all())

import argparse
import asyncio
import sys
from datetime import date
from pathlib import Path

import uvicorn
from sqlalchemy import select

from ahanroba_common.events import Topics
from resana_core import bootstrap, migrate, worker
from resana_core.db import create_sessionmaker
from resana_core.models import HolidayOverride, Org, User
from resana_core.outbox import emit
from resana_core.settings import get_settings


async def _sync(clients_file: str | None) -> None:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(settings.database_url)
    try:
        async with sessionmaker() as session, session.begin():
            await bootstrap.sync_plans(session)
            path = clients_file or (str(settings.clients_file) if settings.clients_file else None)
            if path:
                await bootstrap.sync_clients(session, bootstrap.load_clients(Path(path)))
    finally:
        await engine.dispose()


async def _grant_ops(email: str, on: bool) -> int:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(settings.database_url)
    try:
        async with sessionmaker() as session, session.begin():
            user = await session.scalar(select(User).where(User.email == email.strip().lower()))
            if user is None:
                print(f"no user with email {email}", file=sys.stderr)
                return 1
            user.is_ops = on
            return 0
    finally:
        await engine.dispose()


async def _set_plan(org_id: str, plan_id: str) -> int:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(settings.database_url)
    try:
        async with sessionmaker() as session, session.begin():
            org = await session.get(Org, org_id)
            if org is None:
                print(f"no org {org_id}", file=sys.stderr)
                return 1
            org.plan_id = plan_id
            emit(
                session,
                "core.entitlement.changed",
                {"org_id": org.id, "plan": plan_id},
                topic=Topics.CORE_ENTITLEMENT,
                org_id=org.id,
                subject=org.id,
            )
            return 0
    finally:
        await engine.dispose()


async def _holiday(day: str, action: str, title: str | None) -> None:
    settings = get_settings()
    engine, sessionmaker = create_sessionmaker(settings.database_url)
    try:
        async with sessionmaker() as session, session.begin():
            row = await session.get(HolidayOverride, date.fromisoformat(day))
            if row is None:
                session.add(
                    HolidayOverride(day=date.fromisoformat(day), action=action, title=title)
                )
            else:
                row.action, row.title = action, title
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="resana-core")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("serve")
    sub.add_parser("worker")
    mig = sub.add_parser("migrate")
    mig.add_argument("--clients", default=None)
    ops = sub.add_parser("grant-ops")
    ops.add_argument("email")
    ops.add_argument("--revoke", action="store_true")
    plan = sub.add_parser("set-plan")
    plan.add_argument("org_id")
    plan.add_argument("plan_id")
    hol = sub.add_parser("holiday")
    hol.add_argument("day")
    hol.add_argument("action", choices=["add", "remove"])
    hol.add_argument("--title", default=None)
    args = parser.parse_args()
    settings = get_settings()
    if args.command == "serve":
        uvicorn.run(
            "resana_core.main:create_app",
            factory=True,
            host="0.0.0.0",
            port=settings.port,
            proxy_headers=True,
            forwarded_allow_ips="*",
            log_config=None,
        )
    elif args.command == "worker":
        worker.main()
    elif args.command == "migrate":
        migrate.upgrade(settings.database_url)
        asyncio.run(_sync(args.clients))
    elif args.command == "grant-ops":
        raise SystemExit(asyncio.run(_grant_ops(args.email, not args.revoke)))
    elif args.command == "set-plan":
        raise SystemExit(asyncio.run(_set_plan(args.org_id, args.plan_id)))
    elif args.command == "holiday":
        asyncio.run(_holiday(args.day, args.action, args.title))


if __name__ == "__main__":
    main()

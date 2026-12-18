from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.domain.enums import TaskStatus
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import Task
from ahanroba_api.services.core import notify, now

LEAD = timedelta(minutes=30)


async def remind_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    current = now()
    due = (
        await session.scalars(
            select(Task)
            .where(
                Task.status == TaskStatus.OPEN,
                Task.due_at.is_not(None),
                Task.due_at <= current + LEAD,
                Task.reminded_at.is_(None),
            )
            .order_by(Task.due_at)
            .limit(500)
        )
    ).all()
    for task in due:
        overdue = task.due_at is not None and task.due_at < current
        key = "task_due_overdue" if overdue else "task_due_soon"
        if task.talent_id:
            key = "linked_task_overdue" if overdue else "linked_task_due"
        notify(
            session,
            tenant_id,
            [task.assignee_id],
            "task_due",
            key=key,
            params={} if task.talent_id else {"title": task.title},
            link="/tasks",
        )
        task.reminded_at = current
    await session.flush()
    return {"reminded": len(due)}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, remind_tenant)


def main() -> None:
    run_job("task_due_reminders", run)


if __name__ == "__main__":
    main()

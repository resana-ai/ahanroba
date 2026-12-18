from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ahanroba_api.container import Services
from ahanroba_api.domain.enums import TaskKind
from ahanroba_api.jobs.runner import for_each_tenant
from ahanroba_api.jobs.runner import main as run_job
from ahanroba_api.models import TalentRecord, Task
from ahanroba_api.services import contactability as cty
from ahanroba_api.services.core import admin_ids, now, org_text
from ahanroba_common.ids import new_id


async def remind_tenant(
    services: Services, session: AsyncSession, tenant_id: str
) -> dict[str, int]:
    due = (
        await session.scalars(
            select(TalentRecord).where(
                TalentRecord.snooze_until.is_not(None),
                TalentRecord.snooze_until <= now(),
                TalentRecord.merged_into.is_(None),
            )
        )
    ).all()
    if not due:
        return {"reminders": 0}
    fallback = (await admin_ids(services, tenant_id))[:1]
    title = await org_text(session, tenant_id, "task.not_now_due")
    created = 0
    for record in due:
        assignee = record.owner_id or (fallback[0] if fallback else None)
        source_ref = (
            f"not_now:{record.id}:{record.snooze_until:%Y%m%d}"
            if record.snooze_until
            else f"not_now:{record.id}"
        )
        exists = await session.scalar(select(Task.id).where(Task.source_ref == source_ref))
        if assignee and not exists:
            session.add(
                Task(
                    id=new_id("task"),
                    tenant_id=tenant_id,
                    talent_id=record.id,
                    assignee_id=assignee,
                    kind=str(TaskKind.REMINDER),
                    title=title,
                    due_at=now(),
                    source_ref=source_ref,
                )
            )
            created += 1
        record.snooze_until = None
    await session.flush()
    await cty.recompute(session, tenant_id, [r.id for r in due])
    return {"reminders": created}


async def run(services: Services) -> dict[str, Any]:
    return await for_each_tenant(services, remind_tenant)


def main() -> None:
    run_job("not_now_reminders", run)


if __name__ == "__main__":
    main()

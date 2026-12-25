from types import SimpleNamespace

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from ahanroba_api.db import set_tenant
from ahanroba_api.models import OrgSettingsRow
from ahanroba_api.services import gateway

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

COMPANY = "org_shared_company"


async def link(sessions: async_sessionmaker[AsyncSession], workspace: str, company: str) -> None:
    async with sessions() as session, session.begin():
        await set_tenant(session, workspace)
        session.add(
            OrgSettingsRow(
                id=workspace,
                tenant_id=workspace,
                settings={"kadr_enabled": False, "kadr_org_id": company},
                version=2,
            )
        )


async def test_the_workspaces_linked_to_a_company_are_found_across_tenants(
    sessions: async_sessionmaker[AsyncSession],
) -> None:
    await link(sessions, "org_link_b", COMPANY)
    await link(sessions, "org_link_a", COMPANY)
    await link(sessions, "org_link_c", "org_other_company")
    async with sessions() as session, session.begin():
        await set_tenant(session, "org_link_a")
        visible = (await session.scalars(select(OrgSettingsRow.tenant_id))).all()
    assert visible == ["org_link_a"]

    services = SimpleNamespace(sessionmaker=sessions)
    assert await gateway.linked_workspaces(services, COMPANY) == ["org_link_a", "org_link_b"]
    assert await gateway.linked_workspaces(services, "org_other_company") == ["org_link_c"]
    assert await gateway.linked_workspaces(services, "org_nobody") == []

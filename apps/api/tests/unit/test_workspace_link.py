from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest

from ahanroba_api.context import Ctx
from ahanroba_api.domain.enums import Role
from ahanroba_api.domain.org_settings import OrgSettings, UserSettings
from ahanroba_api.domain.roles import can
from ahanroba_api.services import admin


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("role", "linked", "expected"),
    [
        (Role.RECRUITER, "org_shared", "org_shared"),
        (Role.OWNER, None, None),
        (Role.HIRING_MANAGER, "org_shared", None),
        (Role.VIEWER, "org_shared", None),
    ],
)
async def test_me_exposes_only_the_authorized_shared_link(
    monkeypatch: pytest.MonkeyPatch,
    role: Role,
    linked: str | None,
    expected: str | None,
) -> None:
    settings = AsyncMock(return_value=(OrgSettings(kadr_org_id=linked), 1))
    monkeypatch.setattr(admin, "org_settings", settings)
    monkeypatch.setattr(admin, "user_settings", AsyncMock(return_value=(UserSettings(), 1)))
    monkeypatch.setattr(admin, "org_members", AsyncMock(return_value=[]))
    ctx = cast(
        Ctx,
        SimpleNamespace(
            role=role,
            can=lambda action: can(role, action),
            org_id="org_legacy",
            user_id="usr_synthetic",
            session=object(),
            lang="en",
            services=SimpleNamespace(
                platform=SimpleNamespace(org=AsyncMock(return_value={})),
                settings=SimpleNamespace(one_core=False),
            ),
        ),
    )
    result = await admin.me(ctx)
    assert result.org_id == "org_legacy"
    assert result.shared_org_id == expected
    assert "kadr_org_id" not in result.settings
    if role in {Role.HIRING_MANAGER, Role.VIEWER}:
        settings.assert_not_awaited()
    else:
        settings.assert_awaited_once_with(ctx.session, "org_legacy")

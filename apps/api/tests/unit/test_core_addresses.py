import runpy
from collections.abc import Awaitable, Callable
from pathlib import Path

import httpx
import pytest

from ahanroba_common.platform import CoreError, PlatformClient

pytestmark = pytest.mark.anyio
Call = Callable[[PlatformClient, str], Awaitable[object]]


class Tokens:
    async def token(self) -> str:
        pytest.fail("A rejected address must not request a token")


def client(transport: httpx.MockTransport) -> PlatformClient:
    return PlatformClient("http://core.test/platform/v1", Tokens(), transport=transport)


@pytest.mark.parametrize(
    "call",
    [
        pytest.param(lambda c, value: c.org_members(value), id="org_members"),
        pytest.param(lambda c, value: c.org(value), id="org"),
        pytest.param(
            lambda c, value: c.resume_enrollment(value, "enr", None, org_id="org"),
            id="resume_enrollment",
        ),
        pytest.param(
            lambda c, value: c.resume_enrollment("seq", value, None, org_id="org"),
            id="resume_enrollment_second",
        ),
        pytest.param(lambda c, value: c.verify_otp(value, "123456"), id="verify_otp"),
        pytest.param(lambda c, value: c.dsr_result(value, {}), id="dsr_result"),
        pytest.param(lambda c, value: c.get_message(value, org_id="org"), id="get_message"),
        pytest.param(
            lambda c, value: c.update_sequence(value, "paused", org_id="org"), id="update_sequence"
        ),
        pytest.param(
            lambda c, value: c.stop_enrollment(value, "enr", "reason", org_id="org"),
            id="stop_enrollment",
        ),
        pytest.param(
            lambda c, value: c.stop_enrollment("seq", value, "reason", org_id="org"),
            id="stop_enrollment_second",
        ),
        pytest.param(lambda c, value: c.get_profile(value, org_id="org"), id="get_profile"),
        pytest.param(
            lambda c, value: c.decide_approval(value, "reject", None, org_id="org", token="test"),
            id="decide_approval",
        ),
        pytest.param(
            lambda c, value: c.update_agent_run(value, {}, org_id="org"), id="update_agent_run"
        ),
    ],
)
async def test_the_client_rejects_an_invalid_identifier_before_auth_or_http(call: Call) -> None:
    def refused(req: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected outbound request to {req.url.path}")

    platform = client(httpx.MockTransport(refused))
    try:
        for value in ("", ".", "..", "a/../b", "a\\b", "%2f", "a?other", "a#fragment", "a" * 256):
            with pytest.raises(CoreError) as exc:
                await call(platform, value)
            assert exc.value.status == 404
    finally:
        await platform.aclose()


def test_prompt_registration_rejects_an_invalid_filename_even_if_it_matches_the_id(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = runpy.run_path(
        str(Path(__file__).resolve().parents[4] / "scripts/register_core_prompts.py")
    )
    filename = tmp_path / "item%2fother.yaml"
    filename.write_text("id: prompts/ahanroba/item%2fother\n", encoding="utf-8")
    monkeypatch.setitem(registry["specs"].__globals__, "DIRECTORY", tmp_path)
    with pytest.raises(ValueError, match="namespace"):
        registry["specs"]()

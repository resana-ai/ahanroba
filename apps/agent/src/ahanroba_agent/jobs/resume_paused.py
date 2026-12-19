import asyncio
from typing import Any

import structlog

from ahanroba_agent.container import Services, build_services
from ahanroba_agent.playbook import Playbook
from ahanroba_agent.settings import get_settings
from ahanroba_common.internal import ApiRejected
from ahanroba_common.mission_retry import resumable
from ahanroba_common.platform import CoreError, CoreUnavailable
from ahanroba_common.telemetry import setup_telemetry

log = structlog.get_logger()


async def core_ready(services: Services) -> bool:
    try:
        await services.platform.embeddings(["ping"])
    except CoreError, CoreUnavailable:
        return False
    return True


async def run(services: Services) -> dict[str, Any]:
    params: dict[str, Any] = {"status": "paused", "recoverable": True}
    ready = None
    playbook = Playbook(services)
    eligible = claimed = 0
    while True:
        body = await services.api.call("GET", "/internal/v1/missions", params=params)
        for mission in body["items"]:
            reason = mission.get("reason")
            version = mission.get("version")
            if not resumable(reason) or type(version) is not int or version < 1:
                continue
            eligible += 1
            if ready is None:
                ready = await core_ready(services)
            if not ready:
                continue
            try:
                accepted = await playbook.resume(
                    mission["tenant_id"], mission["id"], version=version, reason=reason
                )
            except ApiRejected as exc:
                if exc.status in {404, 410}:
                    continue
                raise
            claimed += int(accepted)
        cursor = body.get("next_cursor")
        if cursor is None:
            return {"eligible": eligible, "claimed": claimed}
        if not isinstance(cursor, str) or cursor <= params.get("cursor", ""):
            raise ValueError("mission cursor did not advance")
        params = {**params, "cursor": cursor}


def main() -> None:
    settings = get_settings()
    setup_telemetry(None, "ahanroba-agent-job-resume", settings.otel_endpoint)

    async def _run() -> None:
        services = build_services(settings)
        try:
            log.info("job_done", job="resume_paused", **await run(services))
        finally:
            await services.aclose()

    asyncio.run(_run())


if __name__ == "__main__":
    main()

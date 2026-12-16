from collections.abc import Awaitable, Callable

from fastapi import APIRouter, Response, status
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

ReadinessCheck = Callable[[], Awaitable[None]]


def health_router(
    checks: dict[str, ReadinessCheck],
    spared: dict[str, ReadinessCheck] | None = None,
    measure: ReadinessCheck | None = None,
) -> APIRouter:
    """``spared`` is only reported: the service goes on without it (see ``spare``). ``measure``
    refreshes the numbers that are read when ``/metrics`` is asked for."""
    router = APIRouter(include_in_schema=False)

    @router.get("/livez")
    async def livez() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/readyz")
    async def readyz(response: Response) -> dict[str, str]:
        result: dict[str, str] = {"status": "ok"}
        for name, check in {**checks, **(spared or {})}.items():
            try:
                await check()
                result[name] = "ok"
            except Exception:
                result[name] = "unavailable"
                if name in checks:
                    result["status"] = "unavailable"
        if result["status"] != "ok":
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return result

    @router.get("/metrics")
    async def metrics() -> Response:
        if measure is not None:
            await measure()
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return router

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from ahanroba_common.body_limit import BodyLimit
from ahanroba_common.errors import install_problem_handlers
from ahanroba_common.health import health_router
from ahanroba_common.metrics import HttpMetrics
from ahanroba_common.spare import shared
from ahanroba_common.telemetry import setup_telemetry
from ahanroba_search.api import router
from ahanroba_search.container import Services, build_services
from ahanroba_search.settings import Settings, get_settings


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or get_settings()
    holder: dict[str, Services] = {}

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = services is None
        svc = services or build_services(settings)
        holder["services"] = svc
        app.state.services = svc
        try:
            yield
        finally:
            if owned:
                await svc.aclose()

    app = FastAPI(
        title="Ahanroba Search",
        version="1.0.0",
        summary="Hybrid natural-language search over the org talent bank and the discoverable Resana network",
        root_path=settings.root_path,
        lifespan=lifespan,
        docs_url="/docs" if settings.env != "prod" else None,
        redoc_url="/redoc" if settings.env != "prod" else None,
    )
    install_problem_handlers(app)
    setup_telemetry(app, "ahanroba-search", settings.otel_endpoint)
    app.add_middleware(BodyLimit)
    app.add_middleware(HttpMetrics, service="ahanroba-search")

    async def check_index() -> None:
        await holder["services"].index.ping()

    async def check_redis() -> None:
        await shared(holder["services"].redis).ping()

    app.include_router(health_router({"index": check_index}, {"valkey": check_redis}))
    app.include_router(router)
    return app

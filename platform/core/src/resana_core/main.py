import asyncio
import contextlib
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from ahanroba_common.health import health_router
from ahanroba_common.telemetry import configure_logging, setup_telemetry
from resana_core import errors
from resana_core.api import platform, webhooks
from resana_core.container import Services, build_services
from resana_core.settings import PACKAGE_DIR, Settings, get_settings
from resana_core.web import account_pages, auth_pages, oidc


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging()

    async def warm(svc: Services) -> None:
        with contextlib.suppress(Exception):
            await svc.embedder.warm()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        svc = services or await build_services(settings)
        app.state.services = svc
        warming = asyncio.create_task(warm(svc)) if services is None else None
        try:
            yield
        finally:
            if warming is not None:
                warming.cancel()
                await asyncio.gather(warming, return_exceptions=True)
            if services is None:
                await svc.aclose()

    app = FastAPI(
        title="Resana Core",
        version="1.0.0",
        description="Sign in with Resana and the Platform API v1 used by Resana products.",
        lifespan=lifespan,
        docs_url="/platform/docs",
        openapi_url="/platform/openapi.json",
    )
    errors.install(app)

    async def check_db() -> None:
        svc: Services = app.state.services
        async with svc.engine.connect() as conn:
            await conn.execute(text("select 1"))

    app.include_router(health_router({"postgres": check_db}))
    app.mount("/static", StaticFiles(directory=str(PACKAGE_DIR / "static")), name="static")
    app.include_router(oidc.router)
    app.include_router(auth_pages.router)
    app.include_router(account_pages.router)
    app.include_router(platform.router)
    app.include_router(webhooks.router)

    @app.middleware("http")
    async def security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        if settings.secure_cookies:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response

    setup_telemetry(app, "resana-core", settings.otel_endpoint)
    return app

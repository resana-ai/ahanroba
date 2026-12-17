import asyncio
import contextlib
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.routing import Route

from ahanroba_api import problems
from ahanroba_api.api.v1 import router as v1_router
from ahanroba_api.container import Services, build_services
from ahanroba_api.events.outbox import outbox_state, relay_forever
from ahanroba_api.internal.router import router as internal_router
from ahanroba_api.mcp import build_mcp
from ahanroba_api.mcp.server import transport_security
from ahanroba_api.services import gateway
from ahanroba_api.settings import Settings, get_settings
from ahanroba_common import ratelimit
from ahanroba_common.body_limit import BodyLimit
from ahanroba_common.errors import ProblemApp, install_problem_handlers
from ahanroba_common.health import health_router
from ahanroba_common.ids import new_id
from ahanroba_common.metrics import HttpMetrics
from ahanroba_common.spare import shared
from ahanroba_common.telemetry import setup_telemetry
from ahanroba_common.textguard import TextGuard

log = structlog.get_logger()
SLOW_REQUEST_S = 2.0

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-site",
}

TAGS = [
    {
        "name": "talent",
        "description": "Talent records, provenance, contactability, notes and timeline",
    },
    {"name": "imports", "description": "Bulk import with provenance, mapping and revert"},
    {
        "name": "search",
        "description": "Natural-language search over the bank and the discoverable network",
    },
    {"name": "network", "description": "Network profiles and contact requests"},
    {"name": "pools", "description": "Pools, tags, saved views and tasks"},
    {"name": "campaigns", "description": "Consent-aware campaigns, templates and senders"},
    {"name": "inbox", "description": "Classified replies"},
    {"name": "missions", "description": "Agentic sourcing missions and shortlists"},
    {"name": "compliance", "description": "Provenance, retention, DSR and off-limits"},
    {"name": "public", "description": "Candidate preference page"},
    {"name": "ai", "description": "In-page assistant: answers and labels from what a page shows"},
]


def create_app(settings: Settings | None = None, services: Services | None = None) -> FastAPI:
    settings = settings or get_settings()
    ratelimit.configure(settings.rate_limits)
    holder: dict[str, Services] = {}

    def current() -> Services:
        return holder["services"]

    mcp_server = build_mcp(current, lambda: app)
    mcp_http = mcp_server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=transport_security(settings.mcp_allowed_hosts),
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        owned = services is None
        svc = services or build_services(settings)
        holder["services"] = svc
        app.state.services = svc
        try:
            await svc.storage.ensure_bucket()
        except Exception:
            log.warning("bucket_check_failed")
        stop = asyncio.Event()
        relay = (
            asyncio.create_task(relay_forever(svc, stop)) if settings.run_outbox_inline else None
        )
        listed = (
            asyncio.create_task(gateway.keep_registered(settings, stop))
            if gateway.offered(settings) and settings.ecosystem_legacy_registration
            else None
        )
        async with mcp_server.session_manager.run():
            try:
                yield
            finally:
                stop.set()
                for task in (relay, listed):
                    if task is not None:
                        with contextlib.suppress(Exception):
                            await task
                if owned:
                    await svc.aclose()

    app = ProblemApp(
        title="Ahanroba API",
        version="1.0.0",
        summary="Sourcing and talent CRM for Resana Hire",
        description="Talent bank with provenance, consent-aware outreach and agentic sourcing. Errors follow RFC 9457.",
        root_path=settings.root_path,
        lifespan=lifespan,
        openapi_tags=TAGS,
        docs_url="/docs" if settings.env != "prod" else None,
        redoc_url="/redoc" if settings.env != "prod" else None,
    )
    problems.register()
    install_problem_handlers(app)
    app.add_middleware(TextGuard)
    setup_telemetry(app, "ahanroba-api", settings.otel_endpoint)
    app.add_middleware(BodyLimit)
    app.add_middleware(HttpMetrics, service="ahanroba-api")
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=[
                "ETag",
                "Location",
                "RateLimit-Limit",
                "RateLimit-Remaining",
                "RateLimit-Reset",
                "Idempotent-Replayed",
                "Retry-After",
            ],
        )

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id") or new_id("req")
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            elapsed = time.perf_counter() - started
            if elapsed > SLOW_REQUEST_S:
                route = getattr(request.scope.get("route"), "path", "unmatched")
                log.warning(
                    "slow_request", method=request.method, route=route, seconds=round(elapsed, 2)
                )
            structlog.contextvars.unbind_contextvars("request_id")
        response.headers["X-Request-Id"] = request_id
        for key, value in SECURITY_HEADERS.items():
            response.headers.setdefault(key, value)
        return response

    async def check_db() -> None:
        async with current().sessionmaker() as session:
            await session.execute(text("select 1"))

    async def check_redis() -> None:
        await shared(current().redis).ping()

    async def measure() -> None:
        try:
            await outbox_state(current())
        except SQLAlchemyError, OSError:  # the other numbers still answer without the database
            log.warning("outbox_state_unknown")

    app.include_router(health_router({"postgres": check_db}, {"valkey": check_redis}, measure))
    app.include_router(v1_router, prefix="/v1")
    app.include_router(internal_router)
    for route in mcp_http.routes:
        app.router.routes.append(route)
        if isinstance(route, Route) and route.path == "/mcp":
            app.router.routes.append(Route("/mcp/", endpoint=route.endpoint, methods=route.methods))
    return app

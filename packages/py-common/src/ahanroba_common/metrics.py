import time

from prometheus_client import Counter, Gauge, Histogram, start_http_server
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_DURATION = Histogram(
    "http_server_request_duration_seconds",
    "Duration of HTTP server requests",
    ["service", "http_request_method", "http_route", "http_response_status_code"],
    buckets=(0.025, 0.05, 0.1, 0.25, 0.3, 0.5, 0.8, 1.0, 1.5, 2.0, 3.0, 5.0, 10.0, 30.0, 60.0),
)
EVENTS_HANDLED = Counter(
    "ahanroba_events_handled_total",
    "Bus events handled by a consumer",
    ["group", "topic", "outcome"],
)
AI_CALLS = Counter(
    "ahanroba_ai_calls_total",
    "Calls to the Core AI gateway",
    ["prompt", "outcome"],
)
OUTBOX_PUBLISHED = Counter(
    "ahanroba_outbox_published_total",
    "Outbox rows published to the bus",
    ["outcome"],
)
IMPORT_DOCUMENTS = Counter(
    "ahanroba_import_documents_total",
    "Resume documents processed by the import worker",
    ["outcome"],
)
OUTBOX_REFUSED = Gauge(
    "ahanroba_outbox_refused",
    "Rows set aside, by kind (deletion = about a person's erased or exported data); alert above 0",
    ["kind"],
)
OUTBOX_WAITING = Gauge(
    "ahanroba_outbox_oldest_waiting_seconds", "Age of the oldest event or answer still waiting"
)
WEBHOOK_DELIVERIES = Counter(
    "ahanroba_webhook_deliveries_total",
    "Webhook delivery attempts by outcome",
    ["outcome"],
)
WEBHOOK_BACKLOG = Gauge(
    "ahanroba_webhook_backlog_seconds",
    "Age of the oldest webhook delivery that is due and not yet attempted",
)
UNTRACKED_PATHS = frozenset({"/livez", "/readyz", "/metrics"})


class HttpMetrics:
    def __init__(self, app: ASGIApp, service: str) -> None:
        self.app = app
        self.service = service

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] in UNTRACKED_PATHS:
            await self.app(scope, receive, send)
            return
        status = 500
        started = time.perf_counter()

        async def capture(message: Message) -> None:
            nonlocal status
            if message["type"] == "http.response.start":
                status = int(message["status"])
            await send(message)

        try:
            await self.app(scope, receive, capture)
        finally:
            route = getattr(scope.get("route"), "path", None) or "unmatched"
            REQUEST_DURATION.labels(self.service, scope["method"], route, str(status)).observe(
                time.perf_counter() - started
            )


def serve_metrics(port: int | None) -> None:
    if port:
        start_http_server(port)

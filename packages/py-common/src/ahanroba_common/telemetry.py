import logging
import re
from collections.abc import MutableMapping
from typing import Any

import structlog
from fastapi import FastAPI
from opentelemetry import trace
from structlog.tracebacks import ExceptionDictTransformer

_PII_KEYS = frozenset(
    {
        "name",
        "name_fa",
        "name_en",
        "email",
        "phone",
        "mobile",
        "body",
        "message",
        "text",
        "reply",
        "value",
        "contact",
        "contacts",
        "resume",
        "resume_text",
        "address",
        "password",
        "token",
        "authorization",
        "otp",
        "code",
        "first_name",
        "last_name",
        "display_name",
    }
)
# Bounded to RFC 5321 lengths so a long value without an address is scanned in linear time.
_EMAIL = re.compile("[^@\\s]{1,64}@[^@\\s]{1,255}\\.[A-Za-z]{2,}")
_PHONE = re.compile("(?<![\\w.:/-])\\+?\\d(?:[ -]?\\d){9,13}(?![\\w.:/-])")
_SAFE_KEYS = frozenset(
    {"event", "timestamp", "level", "trace_id", "span_id", "request_id", "logger"}
)


def _scrub_text(value: str) -> str:
    return _PHONE.sub("[phone]", _EMAIL.sub("[email]", value))


def scrub_pii(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    for key in list(event):
        if key.casefold() in _PII_KEYS:
            event[key] = "[redacted]"
        elif key == "exception" and isinstance(event[key], list):
            for frame in event[key]:
                if isinstance(frame, dict) and isinstance(frame.get("exc_value"), str):
                    frame["exc_value"] = _scrub_text(frame["exc_value"])
        elif isinstance(event[key], str) and key not in _SAFE_KEYS:
            event[key] = _scrub_text(event[key])
    return event


def _trace_ids(_: Any, __: str, event: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    ctx = trace.get_current_span().get_span_context()
    if ctx.is_valid:
        event["trace_id"] = format(ctx.trace_id, "032x")
        event["span_id"] = format(ctx.span_id, "016x")
    return event


def configure_logging(level: int = logging.INFO) -> None:
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _trace_ids,
            structlog.processors.ExceptionRenderer(ExceptionDictTransformer(show_locals=False)),
            scrub_pii,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(level),
        cache_logger_on_first_use=True,
    )


def setup_telemetry(app: FastAPI | None, service_name: str, endpoint: str | None) -> None:
    configure_logging()
    if not endpoint:
        return
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    provider = TracerProvider(
        resource=Resource.create({"service.name": service_name, "service.namespace": "ahanroba"})
    )
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=endpoint, insecure=True))
    )
    trace.set_tracer_provider(provider)
    HTTPXClientInstrumentor().instrument()
    if app is not None:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor

        FastAPIInstrumentor.instrument_app(app, excluded_urls="livez,readyz,metrics")

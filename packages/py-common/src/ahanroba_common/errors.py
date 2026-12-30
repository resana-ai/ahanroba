from collections.abc import Mapping
from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.routing import iter_route_contexts
from opentelemetry import trace
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.routing import compile_path

PROBLEM_BASE = "https://ahanroba.resana.ai/problems/"
PROBLEM_MEDIA_TYPE = "application/problem+json"
_TITLES: dict[str, tuple[str, str]] = {
    "unauthenticated": ("ورود لازم است", "Authentication required"),
    "invalid-token": ("توکن نامعتبر یا منقضی است", "Invalid or expired token"),
    "insufficient-scope": ("دسترسی کافی ندارید", "Missing scope"),
    "forbidden": ("این کار برای نقش شما مجاز نیست", "Not allowed for your role"),
    "org-required": ("سازمان فعال مشخص نیست", "An active organization is required"),
    "not-found": ("پیدا نشد", "Not found"),
    "conflict": ("تعارض", "Conflict"),
    "version-conflict": ("این مورد در این فاصله تغییر کرده است", "Resource changed"),
    "precondition-required": ("هدر If-Match لازم است", "If-Match header is required"),
    "validation-error": ("ورودی نامعتبر است", "Invalid input"),
    "idempotency-key-required": (
        "هدر Idempotency-Key لازم است",
        "Idempotency-Key header is required",
    ),
    "idempotency-key-reused": (
        "این Idempotency-Key با بدنه\u200cی دیگری استفاده شده",
        "Idempotency key reused",
    ),
    "rate-limited": ("تعداد درخواست\u200cها از سقف گذشته است", "Too many requests"),
    "method-not-allowed": ("این روش برای این آدرس پشتیبانی نمی\u200cشود", "Method not allowed"),
    "unsupported-media-type": ("نوع محتوا پشتیبانی نمی\u200cشود", "Unsupported media type"),
    "core-unavailable": (
        "سرویس رسانا موقتاً در دسترس نیست",
        "Resana Core is temporarily unavailable",
    ),
    "internal-error": ("خطای داخلی", "Internal error"),
}


def register_titles(titles: dict[str, tuple[str, str]]) -> None:
    _TITLES.update(titles)


def title_for(slug: str, lang: str) -> str:
    fa, en = _TITLES.get(slug, (slug.replace("-", " "), slug.replace("-", " ")))
    return en if lang == "en" else fa


class Problem(Exception):
    def __init__(
        self,
        status: int,
        slug: str,
        title: str | None = None,
        detail: str | None = None,
        *,
        headers: dict[str, str] | None = None,
        **extra: Any,
    ) -> None:
        super().__init__(title or slug)
        self.status = status
        self.slug = slug
        self.title = title
        self.detail = detail
        self.headers = headers
        self.extra = extra


def request_lang(request: Request) -> str:
    header = request.headers.get("accept-language", "en").casefold()
    return "fa" if header.startswith("fa") else "en"


def _trace_id() -> str:
    ctx = trace.get_current_span().get_span_context()
    return format(ctx.trace_id, "032x") if ctx.is_valid else ""


def problem_response(
    request: Request,
    status: int,
    slug: str,
    title: str | None = None,
    detail: str | None = None,
    headers: Mapping[str, str] | None = None,
    **extra: Any,
) -> JSONResponse:
    body = {
        "type": PROBLEM_BASE + slug,
        "title": title or title_for(slug, request_lang(request)),
        "status": status,
        "detail": detail,
        "instance": request.url.path,
        "code": slug.replace("-", "_"),
        "trace_id": _trace_id() or request.headers.get("x-request-id", ""),
        **extra,
    }
    return JSONResponse(
        jsonable_encoder(body),
        status_code=status,
        media_type=PROBLEM_MEDIA_TYPE,
        headers=dict(headers) if headers else None,
    )


_STATUS_SLUGS = {
    401: "unauthenticated",
    403: "forbidden",
    404: "not-found",
    405: "method-not-allowed",
    409: "conflict",
    412: "version-conflict",
    415: "unsupported-media-type",
    429: "rate-limited",
}

_MISSING_HEADERS = {
    "idempotency-key": (400, "idempotency-key-required"),
    "if-match": (428, "precondition-required"),
}


def _missing_header(errors: list[dict[str, Any]]) -> tuple[int, str] | None:
    found = [
        _MISSING_HEADERS.get(str(e["loc"][1]).casefold())
        for e in errors
        if e["type"] == "missing" and len(e["loc"]) == 2 and e["loc"][0] == "header"
    ]
    return found[0] if found and len(found) == len(errors) and found[0] else None


def allowed_methods(request: Request) -> str:
    path = request.scope["path"]
    root = request.scope.get("root_path", "")
    if root and path.startswith(root):
        path = path[len(root) :]
    matches = [
        (context.path.count("{"), set(context.methods))
        for context in iter_route_contexts(request.app.routes)
        if context.path and context.methods and compile_path(context.path)[0].match(path)
    ]
    if not matches:
        return ""
    fewest = min(params for params, _ in matches)
    methods = set().union(*(m for params, m in matches if params == fewest))
    return ", ".join(sorted(methods))


def install_problem_handlers(app: FastAPI) -> None:

    @app.exception_handler(Problem)
    async def _problem(request: Request, exc: Problem) -> JSONResponse:
        return problem_response(
            request, exc.status, exc.slug, exc.title, exc.detail, exc.headers, **exc.extra
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "loc": list(e.get("loc", ())),
                "msg": str(e.get("msg", "")),
                "type": str(e.get("type", "")),
            }
            for e in exc.errors()
        ]
        missing = _missing_header(errors)
        if missing is not None:
            return problem_response(request, missing[0], missing[1])
        return problem_response(request, 422, "validation-error", errors=errors)

    @app.exception_handler(StarletteHTTPException)
    async def _http(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        slug = _STATUS_SLUGS.get(exc.status_code, "http-error")
        detail = exc.detail if isinstance(exc.detail, str) else None
        headers = dict(exc.headers or {})
        if exc.status_code == 405:
            headers["Allow"] = allowed_methods(request) or headers.get("Allow", "")
        return problem_response(
            request, exc.status_code, slug, detail=detail, headers=headers or None
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception) -> JSONResponse:
        # the route, not the address: a candidate's address holds a secret token
        route = getattr(request.scope.get("route"), "path", "unknown")
        structlog.get_logger().exception("unhandled_error", route=route)
        return problem_response(request, 500, "internal-error")


class ProblemDetails(BaseModel):
    model_config = ConfigDict(title="Problem", extra="allow")

    type: str
    title: str
    status: int
    detail: str | None = None
    instance: str | None = None
    code: str
    trace_id: str | None = None


PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    status: {
        "description": "Problem details (RFC 9457)",
        "content": {PROBLEM_MEDIA_TYPE: {"schema": {"$ref": "#/components/schemas/Problem"}}},
    }
    for status in (400, 401, 402, 403, 404, 409, 410, 412, 422, 423, 428, 429, 503)
}


class ProblemApp(FastAPI):
    def openapi(self) -> dict[str, Any]:
        schema = super().openapi()
        schemas = schema.setdefault("components", {}).setdefault("schemas", {})
        schemas.setdefault("Problem", ProblemDetails.model_json_schema())
        return schema

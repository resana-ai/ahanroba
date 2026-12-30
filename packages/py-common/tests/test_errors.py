from typing import Annotated

from fastapi import Header
from fastapi.testclient import TestClient

from ahanroba_common.errors import Problem, ProblemApp, install_problem_handlers


def _app() -> TestClient:
    app = ProblemApp()
    install_problem_handlers(app)

    @app.get("/items")
    async def list_items() -> list[str]:
        return []

    @app.post("/items")
    async def create_item(key: Annotated[str, Header(alias="Idempotency-Key")]) -> dict[str, str]:
        return {"key": key}

    @app.post("/items/search")
    async def search_items() -> list[str]:
        return []

    @app.patch("/items/{item_id}")
    async def patch_item(
        item_id: str,
        if_match: Annotated[str, Header(alias="If-Match")],
        limit: int = 1,
    ) -> dict[str, str]:
        return {"id": item_id}

    @app.delete("/items/{item_id}")
    async def delete_item(item_id: str) -> None:
        raise Problem(409, "conflict", detail=item_id)

    return TestClient(app)


def test_method_not_allowed_lists_every_method_of_the_path() -> None:
    client = _app()
    collection = client.request("OPTIONS", "/items")
    assert collection.status_code == 405
    assert collection.headers["allow"] == "GET, POST"
    assert collection.headers["content-type"] == "application/problem+json"
    assert collection.json()["code"] == "method_not_allowed"
    item = client.put("/items/7")
    assert item.headers["allow"] == "DELETE, PATCH"
    literal = client.get("/items/search")
    assert literal.status_code == 405
    assert literal.headers["allow"] == "POST"


def test_method_not_allowed_title_follows_the_language() -> None:
    client = _app()
    default = client.put("/items/7").json()
    en = client.put("/items/7", headers={"Accept-Language": "en-GB"}).json()
    fa = client.put("/items/7", headers={"Accept-Language": "fa-IR,fa;q=0.9"}).json()
    assert default["title"] == "Method not allowed"
    assert en["title"] == "Method not allowed"
    assert fa["title"] == "این روش برای این آدرس پشتیبانی نمی‌شود"


def test_missing_idempotency_key_is_a_specific_bad_request() -> None:
    resp = _app().post("/items")
    assert resp.status_code == 400
    assert resp.json()["type"].endswith("/idempotency-key-required")


def test_missing_if_match_requires_a_precondition() -> None:
    resp = _app().patch("/items/7")
    assert resp.status_code == 428
    assert resp.json()["type"].endswith("/precondition-required")


def test_other_validation_errors_stay_detailed() -> None:
    resp = _app().patch("/items/7?limit=many")
    assert resp.status_code == 422
    body = resp.json()
    assert body["code"] == "validation_error"
    assert {tuple(e["loc"]) for e in body["errors"]} == {
        ("header", "If-Match"),
        ("query", "limit"),
    }


def test_problem_exceptions_render_as_problem_details() -> None:
    resp = _app().delete("/items/9")
    assert resp.status_code == 409
    assert resp.json() == {
        "type": "https://ahanroba.resana.ai/problems/conflict",
        "title": "Conflict",
        "status": 409,
        "detail": "9",
        "instance": "/items/9",
        "code": "conflict",
        "trace_id": "",
    }


def test_problem_schema_is_published_in_openapi() -> None:
    schema = _app().app.openapi()
    assert schema["components"]["schemas"]["Problem"]["title"] == "Problem"


def test_conflict_title_is_localized_without_loading_product_routes() -> None:
    resp = _app().delete("/items/9", headers={"Accept-Language": "fa-IR"})
    assert resp.status_code == 409
    assert resp.json()["title"] == "تعارض"
    assert resp.json()["code"] == "conflict"

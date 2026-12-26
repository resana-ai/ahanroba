import socket
import urllib.request

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from prometheus_client import REGISTRY

from ahanroba_common.health import health_router
from ahanroba_common.metrics import HttpMetrics, serve_metrics


def _count(route: str, status: str, service: str = "svc-test") -> float:
    value = REGISTRY.get_sample_value(
        "http_server_request_duration_seconds_count",
        {
            "service": service,
            "http_request_method": "GET",
            "http_route": route,
            "http_response_status_code": status,
        },
    )
    return value or 0.0


def _app() -> FastAPI:
    app = FastAPI()

    @app.get("/v1/things/{thing_id}")
    async def thing(thing_id: str) -> dict[str, str]:
        if thing_id == "missing":
            from fastapi import HTTPException

            raise HTTPException(404)
        return {"id": thing_id}

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("boom")

    app.include_router(health_router({}))
    app.add_middleware(HttpMetrics, service="svc-test")
    return app


def test_requests_are_measured_by_route_template_and_status() -> None:
    client = TestClient(_app(), raise_server_exceptions=False)
    before_ok = _count("/v1/things/{thing_id}", "200")
    before_missing = _count("/v1/things/{thing_id}", "404")
    before_boom = _count("/boom", "500")
    assert client.get("/v1/things/a1").status_code == 200
    assert client.get("/v1/things/b2").status_code == 200
    assert client.get("/v1/things/missing").status_code == 404
    assert client.get("/boom").status_code == 500
    assert _count("/v1/things/{thing_id}", "200") == before_ok + 2
    assert _count("/v1/things/{thing_id}", "404") == before_missing + 1
    assert _count("/boom", "500") == before_boom + 1


def test_probes_and_unknown_paths_do_not_create_route_series() -> None:
    client = TestClient(_app())
    before = _count("unmatched", "404")
    client.get("/livez")
    client.get("/metrics")
    client.get("/nowhere/at/all")
    assert _count("/livez", "200") == 0
    assert _count("unmatched", "404") == before + 1


def test_worker_metrics_are_served_on_their_own_port() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])
    serve_metrics(port)
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5) as resp:
        body = resp.read().decode()
    assert "ahanroba_events_handled_total" in body
    serve_metrics(None)


@pytest.mark.parametrize("port", [None, 0])
def test_metrics_server_is_optional(port: int | None) -> None:
    serve_metrics(port)

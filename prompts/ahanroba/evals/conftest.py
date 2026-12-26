import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from evalkit import Ai, Report
from stack import start, stop_infra


@pytest.fixture(scope="session")
def ai(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Ai]:
    url = os.environ.get("AHANROBA_EVAL_CORE_URL")
    if url:
        client = Ai(
            url,
            os.environ.get("AHANROBA_EVAL_CLIENT_ID", "ahanroba-api"),
            os.environ["AHANROBA_EVAL_CLIENT_SECRET"],
        )
        yield client
        client.close()
        return
    if not os.environ.get("OPENROUTER_API_KEY"):
        pytest.fail("evals need OPENROUTER_API_KEY or AHANROBA_EVAL_CORE_URL")
    running = start(Path(tmp_path_factory.mktemp("eval-stack")))
    try:
        client = Ai(running.core, "ahanroba-api", running.secrets.clients["ahanroba-api"])
        yield client
        client.close()
    finally:
        running.stop()
        if os.environ.get("AHANROBA_E2E_KEEP_INFRA") != "1":
            stop_infra()


@pytest.fixture
def report(request: pytest.FixtureRequest) -> Iterator[Report]:
    out = Report(request.node.name.removeprefix("test_"))
    yield out
    out.write()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    here = Path(__file__).resolve().parent
    for item in items:
        if item.path.is_relative_to(here):
            item.add_marker(pytest.mark.eval)

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from stack import Stack, start, stop_infra

pytestmark = pytest.mark.e2e


@pytest.fixture(scope="session")
def stack(tmp_path_factory: pytest.TempPathFactory) -> Iterator[Stack]:
    workdir = Path(os.environ.get("AHANROBA_E2E_LOGS") or tmp_path_factory.mktemp("stack"))
    workdir.mkdir(parents=True, exist_ok=True)
    running = start(workdir)
    try:
        yield running
    finally:
        running.stop()
        if os.environ.get("AHANROBA_E2E_KEEP_INFRA") != "1":
            stop_infra()


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    no_model = pytest.mark.skip(reason="needs a live model: set OPENROUTER_API_KEY")
    for item in items:
        if "tests/e2e" in str(item.fspath):
            item.add_marker(pytest.mark.e2e)
            if item.get_closest_marker("ai") and not os.environ.get("OPENROUTER_API_KEY"):
                item.add_marker(no_model)

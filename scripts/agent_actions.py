"""Write docs/agent-actions.md and the tool list of deploy/resana/product.yaml."""

import asyncio
import re
from pathlib import Path
from typing import Any, cast

from ahanroba_api.mcp.catalog import CATALOG
from ahanroba_api.mcp.coverage import document
from ahanroba_api.mcp.server import build_mcp

ROOT = Path(__file__).parents[1]


def described() -> dict[str, str]:
    server = build_mcp(lambda: cast(Any, None))
    return {tool.name: tool.description or "" for tool in asyncio.run(server.list_tools())}


def main() -> None:
    (ROOT / "docs" / "agent-actions.md").write_text(document(described()), encoding="utf-8")
    product = ROOT / "deploy" / "resana" / "product.yaml"
    rows = "".join(f"  {name}: {kind}\n" for name, (kind, _) in CATALOG.items())
    text = product.read_text(encoding="utf-8")
    product.write_text(re.sub(r"(?m)^tools:\n(?:  .*\n)+", f"tools:\n{rows}", text), "utf-8")


if __name__ == "__main__":
    main()

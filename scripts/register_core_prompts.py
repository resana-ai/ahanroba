"""Publish Ahanroba's existing templates to a shared Resana Core v2 prompt registry."""

import argparse
import json
import os
import re
from pathlib import Path
from typing import Any

import httpx
import yaml
from jinja2 import meta
from jinja2.sandbox import SandboxedEnvironment

DIRECTORY = Path(__file__).resolve().parents[1] / "prompts" / "ahanroba"
CORE_CONTEXT = {"locale", "today", "today_jalali", "language"}
ENVIRONMENT = SandboxedEnvironment()


def bind_inputs(source: str) -> str:
    """Core v2 keeps product variables under input. Keep the standalone prompts unchanged."""
    names = meta.find_undeclared_variables(ENVIRONMENT.parse(source)) - CORE_CONTEXT
    prefix = "".join("{% set " + key + " = input.get('" + key + "') %}" for key in sorted(names))
    return prefix + source


def specs() -> dict[str, dict[str, Any]]:
    definitions = {}
    for path in sorted(DIRECTORY.glob("*.yaml")):
        source = yaml.safe_load(path.read_text(encoding="utf-8"))
        identifier = "prompts/ahanroba/" + path.stem
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,254}", path.stem) or identifier != source["id"]:
            raise ValueError(f"Unexpected prompt namespace in {path.name}")
        definitions[identifier] = {
            "title": path.stem.replace("_", " ").title(),
            "system": bind_inputs(source["system"]),
            "user": bind_inputs(source["user"]),
            "output_schema": source["schema"],
            "params": {
                "route": source["tier"],
                "temperature": source["temperature"],
                "max_tokens": source["max_tokens"],
            },
        }
    if not definitions:
        raise ValueError("No Ahanroba prompt definitions found")
    return definitions


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--export", action="store_true", help="Print the specs without publishing")
    arguments = parser.parse_args()
    definitions = specs()
    if arguments.export:
        print(json.dumps(definitions, ensure_ascii=False))
        return
    with httpx.Client(base_url=os.environ["CORE_INTERNAL_URL"].rstrip("/"), timeout=20) as client:
        token = client.post(
            "/oauth/token",
            auth=("ahanroba-api", os.environ["CORE_CLIENT_SECRET_AHANROBA_API"]),
            data={"grant_type": "client_credentials", "scope": "core.ai:write"},
        )
        token.raise_for_status()
        credentials = {"Authorization": "Bearer " + token.json()["access_token"]}
        for identifier, spec in definitions.items():
            result = client.put(
                f"/platform/v1/ai/prompts/{identifier}", json=spec, headers=credentials
            )
            result.raise_for_status()
            print(identifier, result.status_code)


if __name__ == "__main__":
    main()

import json
import sys
from pathlib import Path
from typing import Any

from ahanroba_api.main import create_app
from ahanroba_api.settings import Settings
from ahanroba_common.events import PUBLIC_EVENTS, event_schema


def spec() -> dict[str, Any]:
    app = create_app(Settings.model_construct(env="dev"))
    document: dict[str, Any] = app.openapi()
    document["servers"] = [{"url": "https://api.resana.ai/ahanroba", "description": "Production"}]
    document.setdefault("components", {}).setdefault("securitySchemes", {})["resana"] = {
        "type": "oauth2",
        "flows": {
            "authorizationCode": {
                "authorizationUrl": "https://accounts.resana.ai/oauth/authorize",
                "tokenUrl": "https://accounts.resana.ai/oauth/token",
                "scopes": {
                    f"ahanroba.{resource}:{mode}": f"{mode} {resource}"
                    for resource in (
                        "talent",
                        "imports",
                        "search",
                        "network",
                        "pools",
                        "campaigns",
                        "inbox",
                        "missions",
                        "compliance",
                        "settings",
                    )
                    for mode in ("read", "write")
                }
                | {
                    "ahanroba.contacts:read": "read contact values",
                    "ahanroba.exports:write": "export records",
                },
            }
        },
    }
    document["security"] = [{"resana": []}]
    return document


def main(argv: list[str]) -> None:
    text = json.dumps(spec(), ensure_ascii=False, indent=2, sort_keys=False) + "\n"
    if argv:
        Path(argv[0]).parent.mkdir(parents=True, exist_ok=True)
        Path(argv[0]).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)


def events_main(argv: list[str]) -> None:
    target = Path(argv[0] if argv else "contracts/events")
    target.mkdir(parents=True, exist_ok=True)
    for type_ in sorted(PUBLIC_EVENTS):
        text = json.dumps(event_schema(type_), ensure_ascii=False, indent=2) + "\n"
        (target / f"{type_}.json").write_text(text, encoding="utf-8")

"""Choose today's free OpenRouter models for Resana Core from the public catalog.

    uv run python scripts/free_models.py              # print the environment lines
    uv run python scripts/free_models.py --update .env  # write them into .env (make models)

The catalog is public; no key is read or sent. When it cannot be read, an existing choice in
the file is kept and the command says so.
"""

import sys
from pathlib import Path

from ahanroba_common.freemodels import fetch_choice

KEYS = ("CORE_AI_MODEL_FAST", "CORE_AI_MODEL_SMART", "CORE_AI_FALLBACK_MODELS")


def update(path: Path, lines: dict[str, str]) -> None:
    kept = [
        line
        for line in (path.read_text(encoding="utf-8").splitlines() if path.exists() else [])
        if line.split("=", 1)[0].strip() not in KEYS
    ]
    path.write_text("\n".join([*kept, *(f"{k}='{v}'" for k, v in lines.items())]) + "\n")


def main(argv: list[str]) -> int:
    choice = fetch_choice()
    target = Path(argv[argv.index("--update") + 1]) if "--update" in argv else None
    if choice is None:
        sys.stderr.write("The OpenRouter catalog could not be read or lists no usable free model")
        if target is not None and target.exists():
            sys.stderr.write(f"; keeping the models already in {target.name}\n")
            return 0
        sys.stderr.write("; AI stays off until a model is configured\n")
        return 1
    lines = choice.as_env()
    if target is not None:
        update(target, lines)
    for key, value in lines.items():
        sys.stdout.write(f"{key}='{value}'\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

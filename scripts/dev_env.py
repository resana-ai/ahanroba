import base64
import os
import secrets
import sys
from pathlib import Path

from ahanroba_common.freemodels import fetch_choice

ROOT = Path(__file__).resolve().parents[1]


def token(n: int = 32) -> str:
    return secrets.token_urlsafe(n)


def values() -> dict[str, str]:
    return {
        "POSTGRES_PASSWORD": token(18),
        "CORE_DB_PASSWORD": token(18),
        "AHANROBA_DB_PASSWORD": token(18),
        "AHANROBA_APP_DB_PASSWORD": token(18),
        "CORE_SECRET_KEY": token(48),
        "CONTACT_HASH_KEY": token(48),
        "CONTACT_MASTER_KEY": base64.b64encode(secrets.token_bytes(32)).decode(),
        "CLIENT_SECRET_AHANROBA_API": token(32),
        "CLIENT_SECRET_AHANROBA_SEARCH": token(32),
        "CLIENT_SECRET_AHANROBA_IMPORT": token(32),
        "CLIENT_SECRET_AHANROBA_AGENT": token(32),
        "S3_ACCESS_KEY": token(12),
        "S3_SECRET_KEY": token(24),
        "S3_SSE_KEK": secrets.token_hex(32),
        "SMS_WEBHOOK_SECRET": token(16),
        "OPENROUTER_API_KEY": os.environ.get("OPENROUTER_API_KEY", ""),
    }


def models() -> dict[str, str]:
    """Today's free models from the public OpenRouter catalog; empty when it cannot be read."""
    choice = fetch_choice()
    if choice is None:
        sys.stderr.write("could not choose free models now; run `make models` before `make dev`\n")
        return {}
    return {k: f"'{v}'" for k, v in choice.as_env().items()}


def main(argv: list[str]) -> int:
    target = ROOT / (argv[1] if len(argv) > 1 and not argv[1].startswith("-") else ".env")
    if target.exists() and "--force" not in argv:
        sys.stderr.write(f"{target.name} already exists; pass --force to replace it\n")
        return 1
    lines = {**values(), **models()}
    target.write_text("".join(f"{k}={v}\n" for k, v in lines.items()), encoding="utf-8")
    target.chmod(0o600)
    sys.stdout.write(f"wrote {target.name} with fresh random secrets\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

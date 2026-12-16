"""What a production start refuses."""

import os
import re
from urllib.parse import unquote, urlsplit

PRODUCTION = frozenset({"staging", "prod", "production"})
DEVELOPMENT = re.compile(
    r"^(dev|test|change|example)[-_]|[-_]dev[-_]secret$|change[-_]?me|^(dev|postgres|password)$",
    re.IGNORECASE,
)


def in_production(env: str) -> bool:
    """Production by the service's own setting or by the shared ENVIRONMENT variable."""
    return {env.lower(), os.environ.get("ENVIRONMENT", "").lower()} & PRODUCTION != set()


def weak_secret(value: str, shortest: int = 16) -> bool:
    """A production secret may not be empty, short, or a value meant for a laptop."""
    return len(value.strip()) < shortest or DEVELOPMENT.search(value) is not None


def weak_database(url: str) -> bool:
    """The password is the user name or a well-known default."""
    parts = urlsplit(url)
    password = unquote(parts.password or "")
    return bool(password) and (
        password == unquote(parts.username or "") or DEVELOPMENT.search(password) is not None
    )


def refuse_weak(env: str, *, database_url: str = "", **secrets: tuple[str, int]) -> None:
    """Stop a production start when a secret is missing, too short or a development value."""
    if not in_production(env):
        return
    weak = [name for name, (value, shortest) in secrets.items() if weak_secret(value, shortest)]
    if weak_database(database_url):
        weak.append("database_url")
    if weak:
        raise ValueError(f"missing, short or development value for: {', '.join(weak)}")

import asyncio
import base64
import contextlib
import hashlib
import hmac
import json
import os
import secrets
import socket
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import asyncpg
import boto3
import httpx

from ahanroba_common.freemodels import fetch_choice

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "ahanroba-e2e"
PG_IMAGE = "mirror.gcr.io/library/postgres:18-alpine"
IMAGES = {
    "postgres": PG_IMAGE,
    "kafka": "mirror.gcr.io/redpandadata/redpanda:latest",
    "opensearch": "mirror.gcr.io/opensearchproject/opensearch:3",
    "qdrant": "mirror.gcr.io/qdrant/qdrant:v1.15.5",
    "valkey": "mirror.gcr.io/valkey/valkey:9-alpine",
    "s3": "mirror.gcr.io/chrislusf/seaweedfs:latest",
    "mail": "mirror.gcr.io/axllent/mailpit:latest",
    "clamav": "mirror.gcr.io/clamav/clamav:stable",
}
WEB_URL = os.environ.get("AHANROBA_WEB_URL", "http://localhost:3000")
CALLBACK = f"{WEB_URL}/bff/auth/callback"


class StackError(RuntimeError):
    pass


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def token(n: int = 32) -> str:
    return secrets.token_urlsafe(n)


def docker(*args: str, check: bool = True) -> str:
    result = subprocess.run(["docker", *args], capture_output=True, text=True, check=False)
    if check and result.returncode != 0:
        raise StackError(f"docker {' '.join(args[:3])} failed: {result.stderr.strip()[:400]}")
    return result.stdout.strip()


def wait_for(what: str, probe: Callable[[], bool], timeout: float, interval: float = 1.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with contextlib.suppress(Exception):
            if probe():
                return
        time.sleep(interval)
    raise StackError(f"{what} did not become ready in {timeout:.0f}s")


def http_ok(url: str, accept: tuple[int, ...] = (200,)) -> Callable[[], bool]:
    def probe() -> bool:
        return httpx.get(url, timeout=3).status_code in accept

    return probe


@dataclass
class Container:
    name: str
    ports: dict[int, int]

    def port(self, inner: int) -> int:
        return self.ports[inner]


@dataclass
class Infra:
    postgres: Container
    kafka: Container
    opensearch: Container
    qdrant: Container
    valkey: Container
    s3: Container
    mail: Container
    clamav: Container
    pg_password: str

    @property
    def pg_admin(self) -> str:
        return f"postgresql://postgres:{self.pg_password}@127.0.0.1:{self.postgres.port(5432)}/postgres"

    @property
    def kafka_bootstrap(self) -> str:
        return f"127.0.0.1:{self.kafka.port(19092)}"

    @property
    def mailpit(self) -> str:
        return f"http://127.0.0.1:{self.mail.port(8025)}"


def _existing(name: str) -> Container | None:
    state = docker("inspect", "-f", "{{.State.Running}}", name, check=False)
    if state != "true":
        return None
    raw = json.loads(docker("inspect", "-f", "{{json .NetworkSettings.Ports}}", name))
    ports = {int(k.split("/")[0]): int(v[0]["HostPort"]) for k, v in raw.items() if v}
    return Container(name, ports)


def _run(
    service: str,
    inner_ports: list[int],
    args: list[str],
    env: dict[str, str],
    fixed: dict[int, int] | None = None,
) -> Container:
    name = f"{PREFIX}-{service}"
    if (found := _existing(name)) is not None:
        return found
    docker("rm", "-f", name, check=False)
    ports = {p: (fixed or {}).get(p) or free_port() for p in inner_ports}
    cmd = ["run", "-d", "--name", name, "--label", f"{PREFIX}=1"]
    for inner, outer in ports.items():
        cmd += ["-p", f"127.0.0.1:{outer}:{inner}"]
    for key, value in env.items():
        cmd += ["-e", f"{key}={value}"]
    docker(*cmd, IMAGES[service], *args)
    return Container(name, ports)


def start_infra() -> Infra:
    pg_password = os.environ.get("AHANROBA_E2E_PG_PASSWORD") or "e2e-" + token(12)
    existing_pg = _existing(f"{PREFIX}-postgres")
    if existing_pg is not None:
        pg_password = docker("exec", existing_pg.name, "printenv", "POSTGRES_PASSWORD")
    postgres = _run(
        "postgres", [5432], ["-c", "max_connections=300"], {"POSTGRES_PASSWORD": pg_password}
    )
    kafka_port = (_existing(f"{PREFIX}-kafka") or Container("", {19092: free_port()})).port(19092)
    kafka = _run(
        "kafka",
        [19092],
        [
            "redpanda",
            "start",
            "--mode",
            "dev-container",
            "--smp",
            "1",
            "--memory",
            "1G",
            "--overprovisioned",
            "--kafka-addr",
            f"internal://0.0.0.0:9092,external://0.0.0.0:{19092}",
            "--advertise-kafka-addr",
            f"internal://127.0.0.1:9092,external://127.0.0.1:{kafka_port}",
        ],
        {},
        fixed={19092: kafka_port},
    )
    opensearch = _run(
        "opensearch",
        [9200],
        [],
        {
            "discovery.type": "single-node",
            "DISABLE_SECURITY_PLUGIN": "true",
            "DISABLE_INSTALL_DEMO_CONFIG": "true",
            "OPENSEARCH_JAVA_OPTS": "-Xms512m -Xmx512m",
            "cluster.routing.allocation.disk.watermark.low": "2gb",
            "cluster.routing.allocation.disk.watermark.high": "1gb",
            "cluster.routing.allocation.disk.watermark.flood_stage": "512mb",
        },
    )
    qdrant = _run("qdrant", [6333], [], {})
    valkey = _run("valkey", [6379], [], {})
    s3 = _run(
        "s3",
        [8333],
        [
            "server",
            "-s3",
            "-dir=/data",
            "-s3.port=8333",
            "-volume.max=0",
            "-master.volumeSizeLimitMB=64",
        ],
        {"WEED_S3_SSE_KEK": secrets.token_hex(32)},
    )
    mail = _run(
        "mail",
        [1025, 8025],
        [],
        {"MP_SMTP_AUTH_ACCEPT_ANY": "1", "MP_SMTP_AUTH_ALLOW_INSECURE": "1"},
    )
    clamav = _run("clamav", [3310], [], {})
    infra = Infra(postgres, kafka, opensearch, qdrant, valkey, s3, mail, clamav, pg_password)
    wait_for(
        "postgres",
        lambda: docker("exec", postgres.name, "pg_isready", "-U", "postgres", check=False).endswith(
            "accepting connections"
        ),
        60,
    )
    wait_for(
        "kafka",
        lambda: (
            "true" in docker("exec", kafka.name, "rpk", "cluster", "health", check=False).lower()
        ),
        90,
        2,
    )
    wait_for(
        "opensearch", http_ok(f"http://127.0.0.1:{opensearch.port(9200)}/_cluster/health"), 180, 2
    )
    wait_for("qdrant", http_ok(f"http://127.0.0.1:{qdrant.port(6333)}/readyz"), 60)
    wait_for(
        "valkey",
        lambda: docker("exec", valkey.name, "valkey-cli", "ping", check=False) == "PONG",
        30,
    )
    wait_for("s3", http_ok(f"http://127.0.0.1:{s3.port(8333)}/", (200, 403)), 60)
    wait_for("mailpit", http_ok(f"{infra.mailpit}/api/v1/info"), 30)
    wait_for("clamav", lambda: _clam_ping(clamav.port(3310)), 300, 3)
    return infra


def _clam_ping(port: int) -> bool:
    with socket.create_connection(("127.0.0.1", port), timeout=3) as sock:
        sock.sendall(b"zPING\0")
        return sock.recv(16).startswith(b"PONG")


def stop_infra() -> None:
    names = docker("ps", "-aq", "--filter", f"label={PREFIX}=1", check=False).split()
    if names:
        docker("rm", "-f", *names, check=False)


@dataclass
class Secrets:
    core_secret: str = field(default_factory=lambda: token(48))
    contact_hash_key: str = field(default_factory=lambda: token(48))
    contact_master_key: str = field(
        default_factory=lambda: base64.b64encode(secrets.token_bytes(32)).decode()
    )
    clients: dict[str, str] = field(
        default_factory=lambda: {
            c: token(32)
            for c in ("ahanroba-api", "ahanroba-search", "ahanroba-import", "ahanroba-agent")
        }
    )
    s3_access: str = field(default_factory=lambda: token(12))
    s3_secret: str = field(default_factory=lambda: token(24))
    sms_webhook: str = field(default_factory=lambda: token(16))


ROLES = {
    "resana_core": "CREATEDB",
    "ahanroba": "",
    "ahanroba_app": "NOSUPERUSER NOBYPASSRLS",
}


def role_password(infra: Infra, role: str) -> str:
    return hmac.new(infra.pg_password.encode(), role.encode(), hashlib.sha256).hexdigest()


async def prepare_databases(infra: Infra, suffix: str) -> dict[str, str]:
    conn = await asyncpg.connect(infra.pg_admin)
    core_db, app_db = f"resana_core_{suffix}", f"ahanroba_{suffix}"
    password = {role: role_password(infra, role) for role in ROLES}
    try:
        for role, extra in ROLES.items():
            exists = await conn.fetchval("select 1 from pg_roles where rolname = $1", role)
            verb = "ALTER" if exists else "CREATE"
            await conn.execute(f"{verb} ROLE {role} LOGIN PASSWORD '{password[role]}' {extra}")
        for db, owner in ((core_db, "resana_core"), (app_db, "ahanroba")):
            await conn.execute(f'DROP DATABASE IF EXISTS "{db}" WITH (FORCE)')
            await conn.execute(f'CREATE DATABASE "{db}" OWNER {owner}')
    finally:
        await conn.close()
    host = f"127.0.0.1:{infra.postgres.port(5432)}"
    return {
        "core": f"postgresql+asyncpg://resana_core:{password['resana_core']}@{host}/{core_db}",
        "owner": f"postgresql+asyncpg://ahanroba:{password['ahanroba']}@{host}/{app_db}",
        "app": f"postgresql+asyncpg://ahanroba_app:{password['ahanroba_app']}@{host}/{app_db}",
    }


@dataclass
class Process:
    name: str
    popen: subprocess.Popen[bytes]
    log: Path


@dataclass
class Stack:
    infra: Infra
    secrets: Secrets
    workdir: Path
    ports: dict[str, int]
    env: dict[str, dict[str, str]]
    processes: list[Process] = field(default_factory=list)

    @property
    def core(self) -> str:
        return f"http://127.0.0.1:{self.ports['core']}"

    @property
    def api(self) -> str:
        return f"http://127.0.0.1:{self.ports['api']}"

    @property
    def search(self) -> str:
        return f"http://127.0.0.1:{self.ports['search']}"

    @property
    def inbound_smtp(self) -> tuple[str, int]:
        return ("127.0.0.1", self.ports["inbound"])

    @property
    def mailpit(self) -> str:
        return self.infra.mailpit

    @property
    def smtp(self) -> tuple[str, int]:
        return ("127.0.0.1", self.infra.mail.port(1025))

    def sql(self, query: str, *args: Any) -> list[tuple[Any, ...]]:
        return self._fetch(self.env["migrate_api"]["AHANROBA_DATABASE_URL"], query, *args)

    def core_sql(self, query: str, *args: Any) -> list[tuple[Any, ...]]:
        """Read Resana Core's own tables (agent runs, ledger, approvals)."""
        return self._fetch(self.env["core"]["CORE_DATABASE_URL"], query, *args)

    @staticmethod
    def _fetch(url: str, query: str, *args: Any) -> list[tuple[Any, ...]]:
        async def run() -> list[tuple[Any, ...]]:
            conn = await asyncpg.connect(url.replace("+asyncpg", ""))
            try:
                await conn.execute("select set_config('app.rls_bypass', 'on', false)")
                return [tuple(r) for r in await conn.fetch(query, *args)]
            finally:
                await conn.close()

        return asyncio.run(run())

    def logs(self, name: str, lines: int = 60) -> str:
        proc = next((p for p in self.processes if p.name == name), None)
        if proc is None or not proc.log.exists():
            return ""
        return "\n".join(proc.log.read_text(errors="ignore").splitlines()[-lines:])

    def spawn(self, name: str, module: str, args: list[str], env_key: str) -> Process:
        log = self.workdir / f"{name}.log"
        handle = log.open("wb")
        env = {**os.environ, **self.env[env_key], "PYTHONUNBUFFERED": "1"}
        popen = subprocess.Popen(
            [sys.executable, "-m", module, *args],
            cwd=ROOT,
            env=env,
            stdout=handle,
            stderr=subprocess.STDOUT,
        )
        proc = Process(name, popen, log)
        self.processes.append(proc)
        return proc

    def run_once(
        self, name: str, module: str, args: list[str], env_key: str, timeout: float = 300
    ) -> None:
        log = self.workdir / f"{name}.log"
        env = {**os.environ, **self.env[env_key], "PYTHONUNBUFFERED": "1"}
        with log.open("wb") as handle:
            result = subprocess.run(
                [sys.executable, "-m", module, *args],
                cwd=ROOT,
                env=env,
                stdout=handle,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=False,
            )
        if result.returncode != 0:
            raise StackError(f"{name} failed:\n{log.read_text(errors='ignore')[-3000:]}")

    def wait_ready(self, name: str, url: str, timeout: float = 120) -> None:
        def probe() -> bool:
            proc = next(p for p in self.processes if p.name == name)
            if proc.popen.poll() is not None:
                raise StackError(f"{name} exited:\n{self.logs(name, 80)}")
            return httpx.get(url, timeout=3).status_code == 200

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                if probe():
                    return
            except StackError:
                raise
            except Exception:
                pass
            time.sleep(0.5)
        raise StackError(f"{name} not ready:\n{self.logs(name, 80)}")

    def stop(self) -> None:
        for proc in reversed(self.processes):
            if proc.popen.poll() is None:
                proc.popen.terminate()
        for proc in reversed(self.processes):
            with contextlib.suppress(subprocess.TimeoutExpired):
                proc.popen.wait(timeout=15)
            if proc.popen.poll() is None:
                print(f"{proc.name} did not stop within 15 s; killed", file=sys.stderr)
                proc.popen.kill()
            print(f"{proc.name} exited with {proc.popen.wait()}", file=sys.stderr)
        self.release()

    def release(self) -> None:
        api, search = self.env["api"], self.env["search"]
        opensearch = f"http://127.0.0.1:{self.infra.opensearch.port(9200)}"
        qdrant = f"http://127.0.0.1:{self.infra.qdrant.port(6333)}"
        with contextlib.suppress(Exception):
            httpx.delete(f"{opensearch}/{search['AHANROBA_SEARCH_OPENSEARCH_INDEX']}", timeout=30)
        with contextlib.suppress(Exception):
            httpx.delete(
                f"{qdrant}/collections/{search['AHANROBA_SEARCH_QDRANT_COLLECTION']}", timeout=30
            )
        with contextlib.suppress(Exception):
            delete_bucket(
                api["AHANROBA_S3_ENDPOINT"],
                api["AHANROBA_S3_ACCESS_KEY"],
                api["AHANROBA_S3_SECRET_KEY"],
                api["AHANROBA_S3_BUCKET"],
            )
        databases = [
            self.env["core"]["CORE_DATABASE_URL"].rsplit("/", 1)[1],
            api["AHANROBA_DATABASE_URL"].rsplit("/", 1)[1],
        ]
        with contextlib.suppress(Exception):
            asyncio.run(drop_databases(self.infra, databases))


def delete_bucket(endpoint: str, key: str, secret: str, bucket: str) -> None:
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=key,
        aws_secret_access_key=secret,
        region_name="us-east-1",
    )
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bucket):
        keys = [o["Key"] for o in page.get("Contents", []) if "Key" in o]
        if keys:
            s3.delete_objects(Bucket=bucket, Delete={"Objects": [{"Key": k} for k in keys]})
    s3.delete_bucket(Bucket=bucket)


async def drop_databases(infra: Infra, names: list[str]) -> None:
    conn = await asyncpg.connect(infra.pg_admin)
    try:
        for name in names:
            await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
    finally:
        await conn.close()


def ai_env() -> dict[str, str]:
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        return {"CORE_AI_PROVIDER": "none"}
    # Free models come and go; read today's catalog unless the run pins its models.
    models = [m for m in os.environ.get("AHANROBA_E2E_MODELS", "").split(",") if m]
    fallbacks = [m for m in os.environ.get("AHANROBA_E2E_FALLBACK_MODELS", "").split(",") if m]
    if not models:
        choice = fetch_choice()
        if choice is None:
            sys.stderr.write("No usable free model in the OpenRouter catalog; AI is off\n")
            return {"CORE_AI_PROVIDER": "none"}
        models, fallbacks = [choice.fast, choice.smart], fallbacks or list(choice.fallbacks)
    return {
        "CORE_AI_PROVIDER": "openai",
        "CORE_OPENAI_BASE_URL": "https://openrouter.ai/api/v1",
        "CORE_OPENAI_API_KEY": key,
        "CORE_AI_MODEL_FAST": models[0],
        "CORE_AI_MODEL_SMART": models[-1],
        "CORE_AI_FALLBACK_MODELS": json.dumps(fallbacks),
        "CORE_AI_FREE_MODELS_ONLY": "true",
        "CORE_AI_EXTRA_BODY": json.dumps({"reasoning": {"enabled": False}}),
        "CORE_AI_APP_NAME": "Ahanroba e2e",
    }


def build_env(
    infra: Infra,
    sec: Secrets,
    urls: dict[str, str],
    ports: dict[str, int],
    workdir: Path,
    suffix: str,
) -> dict[str, dict[str, str]]:
    core_url = f"http://127.0.0.1:{ports['core']}"
    api_url = f"http://127.0.0.1:{ports['api']}"
    search_url = f"http://127.0.0.1:{ports['search']}"
    s3_url = f"http://127.0.0.1:{infra.s3.port(8333)}"
    redis = f"redis://127.0.0.1:{infra.valkey.port(6379)}"
    bucket = f"ahanroba-{suffix}"
    model_cache = os.environ.get("AHANROBA_E2E_MODEL_CACHE", str(ROOT / ".cache" / "models"))
    core = {
        "CORE_ENV": "test",
        "CORE_ACCESS_TOKEN_TTL_S": "3600",
        "CORE_PUBLIC_URL": core_url,
        "CORE_PORT": str(ports["core"]),
        "CORE_DATABASE_URL": urls["core"],
        "CORE_SECRET_KEY": sec.core_secret,
        "CORE_CONTACT_HASH_KEY": sec.contact_hash_key,
        "CORE_KAFKA_BOOTSTRAP": infra.kafka_bootstrap,
        "CORE_CLIENTS_FILE": str(ROOT / "deploy" / "core" / "clients.yaml"),
        "AHANROBA_WEB_URL": WEB_URL,
        "CORE_SMTP_HOST": "127.0.0.1",
        "CORE_SMTP_PORT": str(infra.mail.port(1025)),
        "CORE_SMTP_STARTTLS": "false",
        "CORE_MAIL_FROM": "Resana <no-reply@resana.test>",
        "CORE_INBOUND_DOMAIN": "reply.resana.test",
        "CORE_INBOUND_HOST": "127.0.0.1",
        "CORE_INBOUND_PORT": str(ports["inbound"]),
        "CORE_CLAMAV_HOST": "127.0.0.1",
        "CORE_CLAMAV_PORT": str(infra.clamav.port(3310)),
        "CORE_MODEL_CACHE_DIR": model_cache,
        "CORE_PROMPTS_DIR": str(ROOT / "prompts"),
        "CORE_PRODUCT_URL": WEB_URL,
        "CORE_SMS_WEBHOOK_SECRET": sec.sms_webhook,
        "CORE_SCHEDULER_INTERVAL_S": "1",
        "CORE_REFRESH_REUSE_GRACE_S": "3",
        **ai_env(),
        **{f"CORE_CLIENT_SECRET_{c.upper().replace('-', '_')}": s for c, s in sec.clients.items()},
    }
    api = {
        "AHANROBA_ENV": "test",
        "AHANROBA_PORT": str(ports["api"]),
        "AHANROBA_PUBLIC_URL": WEB_URL,
        "AHANROBA_SENDING_DOMAIN": "mail.resana.test",
        "AHANROBA_WEBHOOKS_ALLOW_PRIVATE_TARGETS": "true",
        "AHANROBA_RATE_LIMITS": json.dumps({"reads": [100_000, 60], "writes": [100_000, 60]}),
        "AHANROBA_DATABASE_URL": urls["app"],
        "AHANROBA_REDIS_URL": f"{redis}/0",
        "AHANROBA_KAFKA_BOOTSTRAP": infra.kafka_bootstrap,
        "AHANROBA_CONSUMER_GROUP": f"ahanroba-api-{suffix}",
        "AHANROBA_OIDC_ISSUER": core_url,
        "AHANROBA_OIDC_JWKS_URL": f"{core_url}/oauth/jwks",
        "AHANROBA_PLATFORM_API_URL": f"{core_url}/platform/v1",
        "AHANROBA_PLATFORM_TOKEN_URL": f"{core_url}/oauth/token",
        "AHANROBA_PLATFORM_CLIENT_ID": "ahanroba-api",
        "AHANROBA_PLATFORM_CLIENT_SECRET": sec.clients["ahanroba-api"],
        "AHANROBA_SEARCH_URL": search_url,
        "AHANROBA_CONTACT_MASTER_KEY": sec.contact_master_key,
        "AHANROBA_CONTACT_HASH_KEY": sec.contact_hash_key,
        "AHANROBA_S3_ENDPOINT": s3_url,
        "AHANROBA_S3_PUBLIC_ENDPOINT": s3_url,
        "AHANROBA_S3_BUCKET": bucket,
        "AHANROBA_S3_ACCESS_KEY": sec.s3_access,
        "AHANROBA_S3_SECRET_KEY": sec.s3_secret,
        "AHANROBA_MCP_ALLOWED_HOSTS": json.dumps(
            [f"127.0.0.1:{ports['api']}", f"localhost:{ports['api']}"]
        ),
    }
    migrate_api = {**api, "AHANROBA_DATABASE_URL": urls["owner"]}
    search = {
        "AHANROBA_SEARCH_ENV": "test",
        "AHANROBA_SEARCH_PORT": str(ports["search"]),
        "AHANROBA_SEARCH_OPENSEARCH_URL": f"http://127.0.0.1:{infra.opensearch.port(9200)}",
        "AHANROBA_SEARCH_OPENSEARCH_INDEX": f"ahanroba-talent-{suffix}",
        "AHANROBA_SEARCH_QDRANT_URL": f"http://127.0.0.1:{infra.qdrant.port(6333)}",
        "AHANROBA_SEARCH_QDRANT_COLLECTION": f"ahanroba_talent_{suffix}",
        "AHANROBA_SEARCH_REDIS_URL": f"{redis}/1",
        "AHANROBA_SEARCH_KAFKA_BOOTSTRAP": infra.kafka_bootstrap,
        "AHANROBA_SEARCH_CONSUMER_GROUP": f"ahanroba-search-{suffix}",
        "AHANROBA_SEARCH_API_INTERNAL_URL": api_url,
        "AHANROBA_SEARCH_OIDC_ISSUER": core_url,
        "AHANROBA_SEARCH_OIDC_JWKS_URL": f"{core_url}/oauth/jwks",
        "AHANROBA_SEARCH_PLATFORM_API_URL": f"{core_url}/platform/v1",
        "AHANROBA_SEARCH_PLATFORM_TOKEN_URL": f"{core_url}/oauth/token",
        "AHANROBA_SEARCH_CLIENT_SECRET": sec.clients["ahanroba-search"],
    }
    importer = {
        "AHANROBA_IMPORT_ENV": "test",
        "AHANROBA_IMPORT_KAFKA_BOOTSTRAP": infra.kafka_bootstrap,
        "AHANROBA_IMPORT_CONSUMER_GROUP": f"ahanroba-import-{suffix}",
        "AHANROBA_IMPORT_API_INTERNAL_URL": api_url,
        "AHANROBA_IMPORT_PLATFORM_API_URL": f"{core_url}/platform/v1",
        "AHANROBA_IMPORT_PLATFORM_TOKEN_URL": f"{core_url}/oauth/token",
        "AHANROBA_IMPORT_CLIENT_SECRET": sec.clients["ahanroba-import"],
        "AHANROBA_IMPORT_CONTACT_HASH_KEY": sec.contact_hash_key,
        "AHANROBA_IMPORT_S3_ENDPOINT": s3_url,
        "AHANROBA_IMPORT_S3_BUCKET": bucket,
        "AHANROBA_IMPORT_S3_ACCESS_KEY": sec.s3_access,
        "AHANROBA_IMPORT_S3_SECRET_KEY": sec.s3_secret,
    }
    agent = {
        "AHANROBA_AGENT_ENV": "test",
        "AHANROBA_AGENT_DATABASE_URL": urls["owner"],
        "AHANROBA_AGENT_KAFKA_BOOTSTRAP": infra.kafka_bootstrap,
        "AHANROBA_AGENT_CONSUMER_GROUP": f"ahanroba-agent-{suffix}",
        "AHANROBA_AGENT_API_INTERNAL_URL": api_url,
        "AHANROBA_AGENT_SEARCH_INTERNAL_URL": search_url,
        "AHANROBA_AGENT_PLATFORM_API_URL": f"{core_url}/platform/v1",
        "AHANROBA_AGENT_PLATFORM_TOKEN_URL": f"{core_url}/oauth/token",
        "AHANROBA_AGENT_CLIENT_SECRET": sec.clients["ahanroba-agent"],
    }
    return {
        "core": core,
        "api": api,
        "migrate_api": migrate_api,
        "search": search,
        "import": importer,
        "agent": agent,
    }


def start(workdir: Path) -> Stack:
    infra = start_infra()
    suffix = secrets.token_hex(3)
    sec = Secrets()
    urls = asyncio.run(prepare_databases(infra, suffix))
    ports = {name: free_port() for name in ("core", "api", "search", "inbound")}
    env = build_env(infra, sec, urls, ports, workdir, suffix)
    stack = Stack(infra, sec, workdir, ports, env)
    try:
        stack.run_once("core-migrate", "resana_core", ["migrate"], "core")
        stack.run_once("api-migrate", "ahanroba_api", ["migrate"], "migrate_api")
        stack.run_once("agent-migrate", "ahanroba_agent", ["migrate"], "agent")
        stack.spawn("core", "resana_core", ["serve"], "core")
        stack.spawn("core-worker", "resana_core", ["worker"], "core")
        stack.wait_ready("core", f"{stack.core}/readyz")
        stack.spawn("api", "ahanroba_api", ["serve"], "api")
        stack.spawn("api-worker", "ahanroba_api", ["worker"], "api")
        stack.spawn("search", "ahanroba_search", ["serve"], "search")
        stack.spawn("search-worker", "ahanroba_search", ["worker"], "search")
        stack.spawn("import-worker", "ahanroba_import", [], "import")
        stack.spawn("agent-worker", "ahanroba_agent", ["worker"], "agent")
        stack.wait_ready("api", f"{stack.api}/readyz")
        stack.wait_ready("search", f"{stack.search}/readyz")
    except BaseException:
        stack.stop()
        raise
    return stack


def describe(stack: Stack) -> dict[str, Any]:
    return {
        "core": stack.core,
        "api": stack.api,
        "search": stack.search,
        "mailpit": stack.mailpit,
        "logs": str(stack.workdir),
    }

import re
from functools import lru_cache
from typing import Any, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ahanroba_common.errors import Problem
from ahanroba_common.secrets import in_production, refuse_weak


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AHANROBA_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: str = Field(
        "dev",
        description="Deployment environment; `prod` hides the interactive docs and the internal job endpoints",
    )
    root_path: str = Field(
        "", description="ASGI root path when the service is mounted under a prefix"
    )
    port: int = Field(8000, description="HTTP port")
    rate_limits: dict[str, tuple[int, int]] = Field(
        {}, description='Overrides for named rate limits as JSON, for example {"reads": [120, 60]}'
    )
    public_url: str = Field(
        "http://localhost:3000",
        description="Public origin of the web app, used in links inside messages",
    )
    sending_domain: str = Field(
        "", description="Verified domain of the Resana sending identity for campaign mail"
    )
    outreach_enabled: bool | None = Field(
        None,
        description="Permit outbound contact after sender verification. Off by default in production",
    )
    database_url: str = Field(
        "postgresql+asyncpg://ahanroba:ahanroba@localhost:5432/ahanroba",
        description="Postgres URL for the RLS-restricted application role",
    )
    db_pool_size: int = Field(
        10,
        ge=1,
        le=100,
        description="Open database connections of one process; "
        "(pool + overflow) x processes stays below the database's limit",
    )
    db_max_overflow: int = Field(
        5, ge=0, le=100, description="Extra database connections of one process under load"
    )
    redis_url: str = Field(
        "redis://localhost:6379/0",
        description="Valkey URL for idempotency keys, rate limits, caches and job locks",
    )
    kafka_bootstrap: str = Field(
        "localhost:9092", description="Kafka or Redpanda bootstrap servers"
    )
    oidc_issuer: str = Field("http://localhost:8090", description="Resana Core OIDC issuer")
    oidc_jwks_url: str = Field(
        "http://localhost:8090/oauth/jwks", description="JWKS URL used to verify Resana Core tokens"
    )
    oidc_audience: str = Field("ahanroba", description="Audience required on user access tokens")
    internal_audience: str = Field(
        "ahanroba-internal", description="Audience of service tokens accepted on /internal/v1"
    )
    platform_api_url: str = Field(
        "http://localhost:8090/platform/v1", description="Resana Core Platform API v1 base URL"
    )
    platform_token_url: str = Field(
        "http://localhost:8090/oauth/token",
        description="Resana Core OAuth token endpoint for the client-credentials grant",
    )
    platform_client_id: str = Field(
        "ahanroba-api", description="OAuth client id of ahanroba-api in Resana Core"
    )
    platform_client_secret: SecretStr = Field(
        description="OAuth client secret of ahanroba-api in Resana Core"
    )
    kadr_api_url: str | None = Field(
        None, description="Kadr's API in the Resana Hire Stack; unset = Kadr is not reachable"
    )
    ecosystem_token_url: str | None = Field(
        None, description="Token endpoint of the shared Resana Core for partner calls to Kadr"
    )
    ecosystem_client_id: str = Field(
        "ahanroba-api", description="Ahanroba's partner client in the shared Resana Core"
    )
    ecosystem_client_secret: SecretStr = Field(
        SecretStr(""), description="Secret of the partner client (Vault in staging and production)"
    )
    ecosystem_issuer: str | None = Field(
        None,
        description="Issuer on the shared Resana Core's tokens, its public URL; unset = the origin "
        "of ecosystem_token_url",
    )
    ecosystem_mcp_url: str | None = Field(
        None,
        description="How the shared Resana Core reaches this API for its MCP gateway (/mcp is "
        "added); unset = Ahanroba's tools are not offered to the browser companion and Copilot",
    )
    ecosystem_legacy_registration: bool = Field(
        False,
        description="Use the v1 gateway registration API. Core v2 loads deploy/resana/product.yaml.",
    )
    internal_clients: list[str] = Field(
        ["ahanroba-import", "ahanroba-search", "ahanroba-agent"],
        description="Service clients allowed to call /internal/v1",
    )
    search_url: str = Field("http://localhost:8001", description="Base URL of ahanroba-search")
    contact_master_key: SecretStr = Field(
        description="Base64 32-byte key that encrypts contact values at rest"
    )
    contact_hash_key: SecretStr = Field(
        description="Keyed-hash secret for contact values; must match Core and every Ahanroba service"
    )
    s3_endpoint: str | None = Field(
        "http://localhost:9000", description="S3-compatible object storage endpoint"
    )
    s3_public_endpoint: str | None = Field(
        None,
        description="Public object storage origin. Leave empty to disable browser file links",
    )
    s3_bucket: str = Field("ahanroba", description="Bucket for uploads, resumes and exports")
    s3_access_key: SecretStr = Field(description="Object storage access key")
    s3_secret_key: SecretStr = Field(description="Object storage secret key")
    s3_region: str = Field("us-east-1", description="Object storage region")
    upload_part_size_mb: int = Field(64, description="Part size of multipart uploads in MiB")
    ai_deadline_s: float = Field(
        15.0,
        description="Deadline for AI calls inside interactive requests before falling back to rules",
    )
    assist_deadline_s: float = Field(
        20.0,
        gt=0,
        le=120,
        description="Time the in-page assistant waits for the model before it answers from rules",
    )
    otel_endpoint: str | None = Field(
        None, description="OTLP gRPC endpoint for traces; tracing is off when unset"
    )
    metrics_port: int | None = Field(
        None, description="Port for the worker's Prometheus endpoint; off when unset"
    )
    cors_origins: list[str] = Field(
        [], description="Origins allowed by CORS; empty when the web app proxies every call"
    )
    authz_cache_s: int = Field(60, description="Seconds a resolved org membership is cached")
    run_outbox_inline: bool = Field(
        False, description="Relay the outbox inside the HTTP process instead of the worker"
    )
    mcp_allowed_hosts: list[str] = Field(
        [],
        description="Host headers accepted by the MCP endpoint; empty turns DNS-rebinding protection off",
    )
    dev_scheduler: bool = Field(
        False, description="Let the API worker run the scheduled jobs itself instead of CronJobs"
    )
    consumer_group: str = Field("ahanroba-api", description="Kafka consumer group of the worker")
    webhooks_allow_private_targets: bool = Field(
        False,
        description="Let webhooks reach plain HTTP and private or loopback addresses; development and tests only",
    )

    @model_validator(mode="after")
    def production_gateway(self) -> Self:
        self.sending_domain = self.sending_domain.strip().lower()
        self.s3_public_endpoint = (self.s3_public_endpoint or "").strip().rstrip("/") or None
        if self.outreach_enabled and (
            "." not in self.sending_domain
            or len(self.sending_domain) > 253
            or not all(
                re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                for label in self.sending_domain.split(".")
            )
        ):
            raise ValueError("outreach_enabled requires a verified sending_domain")
        if not in_production(self.env):
            return self
        if self.s3_public_endpoint:
            url = urlsplit(self.s3_public_endpoint)
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.path
                or url.query
                or url.fragment
            ):
                raise ValueError("s3_public_endpoint must be a public HTTPS origin")
        refuse_weak(
            self.env,
            database_url=self.database_url,
            platform_client_secret=(self.platform_client_secret.get_secret_value(), 16),
            contact_master_key=(self.contact_master_key.get_secret_value(), 32),
            contact_hash_key=(self.contact_hash_key.get_secret_value(), 32),
        )
        if not any(host.strip() for host in self.mcp_allowed_hosts):
            raise ValueError("mcp_allowed_hosts must include the Core gateway target")
        if self.webhooks_allow_private_targets:
            raise ValueError("webhooks_allow_private_targets is for development only")
        # The standalone stack needs no partner credentials. A partially wired shared
        # deployment otherwise silently falls back to local-only token verification.
        if self.ecosystem_mcp_url or self.ecosystem_token_url or self.kadr_api_url:
            if not self.ecosystem_token_url or not self.shared_core_url:
                raise ValueError("ecosystem_token_url is required for shared Core")
            if not self.ecosystem_client_secret.get_secret_value().strip():
                raise ValueError("ecosystem_client_secret is required for shared Core")
        return self

    @property
    def can_send(self) -> bool:
        if self.outreach_enabled is None:
            return bool(self.sending_domain) and self.env in {"test", "dev"}
        return self.outreach_enabled and bool(self.sending_domain)

    def require_sender(self) -> None:
        if not self.can_send:
            raise Problem(503, "sender-unavailable")

    @property
    def one_core(self) -> bool:
        return bool(
            self.ecosystem_token_url
        ) and self.shared_core_issuer == self.oidc_issuer.rstrip("/")

    @property
    def shared_core_url(self) -> str | None:
        """Where this service reaches the shared Resana Core: the origin of its token endpoint."""
        if not self.ecosystem_token_url:
            return None
        return self.ecosystem_token_url.split("/oauth/", 1)[0].rstrip("/")

    @property
    def shared_core_issuer(self) -> str | None:
        """The issuer the shared Resana Core puts on its tokens."""
        if self.ecosystem_issuer:
            return self.ecosystem_issuer.rstrip("/")
        return self.shared_core_url


@lru_cache
def get_settings() -> Settings:
    overrides: dict[str, Any] = {}
    return Settings(**overrides)

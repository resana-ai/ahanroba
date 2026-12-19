from functools import lru_cache
from typing import Any, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ahanroba_common.secrets import refuse_weak


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AHANROBA_AGENT_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: str = Field(
        "dev",
        description="Deployment environment; `prod` hides the interactive docs and the internal job endpoints",
    )
    database_url: str = Field(
        "postgresql+asyncpg://ahanroba:ahanroba@localhost:5432/ahanroba",
        description="Postgres URL of the agent's run and ledger tables",
    )
    kafka_bootstrap: str = Field(
        "localhost:9092", description="Kafka or Redpanda bootstrap servers"
    )
    consumer_group: str = Field("ahanroba-agent", description="Kafka consumer group of the worker")
    api_internal_url: str = Field(
        "http://localhost:8000", description="Base URL of ahanroba-api for internal service calls"
    )
    search_internal_url: str = Field(
        "http://localhost:8001", description="Base URL of ahanroba-search"
    )
    platform_api_url: str = Field(
        "http://localhost:8090/platform/v1", description="Resana Core Platform API v1 base URL"
    )
    platform_token_url: str = Field(
        "http://localhost:8090/oauth/token",
        description="Resana Core OAuth token endpoint for the client-credentials grant",
    )
    client_id: str = Field(
        "ahanroba-agent", description="OAuth client id of ahanroba-agent in Resana Core"
    )
    client_secret: SecretStr = Field(
        description="OAuth client secret of this service in Resana Core"
    )
    max_runtime_s: int = Field(1800, description="Wall-clock limit of one mission run in seconds")
    search_limit: int = Field(50, description="Results requested per search query")
    min_score: float = Field(0.35, description="Minimum match score for the shortlist")
    progress_every: int = Field(10, description="Candidates between progress updates")
    otel_endpoint: str | None = Field(
        None, description="OTLP gRPC endpoint for traces; tracing is off when unset"
    )
    metrics_port: int | None = Field(
        None, description="Port for the worker's Prometheus endpoint; off when unset"
    )

    @model_validator(mode="after")
    def production_secrets(self) -> Self:
        refuse_weak(
            self.env,
            database_url=self.database_url,
            client_secret=(self.client_secret.get_secret_value(), 16),
        )
        return self


@lru_cache
def get_settings() -> Settings:
    overrides: dict[str, Any] = {}
    return Settings(**overrides)

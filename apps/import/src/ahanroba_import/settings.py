from functools import lru_cache
from typing import Any, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ahanroba_common.secrets import refuse_weak


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AHANROBA_IMPORT_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: str = Field(
        "dev",
        description="Deployment environment; `prod` hides the interactive docs and the internal job endpoints",
    )
    kafka_bootstrap: str = Field(
        "localhost:9092", description="Kafka or Redpanda bootstrap servers"
    )
    consumer_group: str = Field("ahanroba-import", description="Kafka consumer group of the worker")
    api_internal_url: str = Field(
        "http://localhost:8000", description="Base URL of ahanroba-api for internal service calls"
    )
    platform_api_url: str = Field(
        "http://localhost:8090/platform/v1", description="Resana Core Platform API v1 base URL"
    )
    platform_token_url: str = Field(
        "http://localhost:8090/oauth/token",
        description="Resana Core OAuth token endpoint for the client-credentials grant",
    )
    client_id: str = Field(
        "ahanroba-import", description="OAuth client id of ahanroba-import in Resana Core"
    )
    client_secret: SecretStr = Field(
        description="OAuth client secret of this service in Resana Core"
    )
    contact_hash_key: SecretStr = Field(
        description="Keyed-hash secret for contact values; must match Core and every Ahanroba service"
    )
    s3_endpoint: str | None = Field(
        "http://localhost:9000", description="S3-compatible object storage endpoint"
    )
    s3_bucket: str = Field("ahanroba", description="Bucket for uploads, resumes and exports")
    s3_access_key: SecretStr = Field(description="Object storage access key")
    s3_secret_key: SecretStr = Field(description="Object storage secret key")
    s3_region: str = Field("us-east-1", description="Object storage region")
    chunk_size: int = Field(500, description="Records committed per chunk")
    parse_concurrency: int = Field(8, description="Documents parsed in parallel")
    max_archive_entries: int = Field(10_000, description="Maximum files inside one zip archive")
    max_archive_bytes: int = Field(
        4 * 1024**3, description="Maximum uncompressed size of one archive in bytes"
    )
    max_entry_bytes: int = Field(25 * 1024**2, description="Maximum size of one document in bytes")
    max_rows: int = Field(200_000, description="Maximum spreadsheet rows in one batch")
    raw_retention_days: int = Field(7, description="Days raw uploads are kept after commit")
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
            client_secret=(self.client_secret.get_secret_value(), 16),
            contact_hash_key=(self.contact_hash_key.get_secret_value(), 32),
        )
        return self


@lru_cache
def get_settings() -> Settings:
    overrides: dict[str, Any] = {}
    return Settings(**overrides)

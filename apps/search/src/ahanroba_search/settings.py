from functools import lru_cache
from typing import Any, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from ahanroba_common.secrets import refuse_weak


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AHANROBA_SEARCH_", env_file=".env", extra="ignore", hide_input_in_errors=True
    )

    env: str = Field(
        "dev",
        description="Deployment environment; `prod` hides the interactive docs and the internal job endpoints",
    )
    root_path: str = Field(
        "", description="ASGI root path when the service is mounted under a prefix"
    )
    port: int = Field(8001, description="HTTP port")
    opensearch_url: str = Field("http://localhost:9200", description="OpenSearch URL")
    opensearch_username: SecretStr | None = Field(
        None, description="Basic authentication username for OpenSearch or its private proxy"
    )
    opensearch_password: SecretStr | None = Field(
        None, description="Basic authentication password paired with the OpenSearch username"
    )
    opensearch_index: str = Field(
        "ahanroba-talent", description="OpenSearch index of talent documents"
    )
    qdrant_url: str = Field("http://localhost:6333", description="Qdrant URL")
    qdrant_api_key: SecretStr | None = Field(
        None, description="API key for the authenticated Qdrant endpoint"
    )
    qdrant_collection: str = Field(
        "ahanroba_talent", description="Qdrant collection of talent vectors"
    )
    redis_url: str = Field(
        "redis://localhost:6379/1", description="Valkey URL for search sessions and the AI cache"
    )
    kafka_bootstrap: str = Field(
        "localhost:9092", description="Kafka or Redpanda bootstrap servers"
    )
    consumer_group: str = Field("ahanroba-search", description="Kafka consumer group of the worker")
    api_internal_url: str = Field(
        "http://localhost:8000", description="Base URL of ahanroba-api for internal service calls"
    )
    oidc_issuer: str = Field("http://localhost:8090", description="Resana Core OIDC issuer")
    oidc_jwks_url: str = Field(
        "http://localhost:8090/oauth/jwks", description="JWKS URL used to verify Resana Core tokens"
    )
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
    client_id: str = Field(
        "ahanroba-search", description="OAuth client id of ahanroba-search in Resana Core"
    )
    client_secret: SecretStr = Field(
        description="OAuth client secret of this service in Resana Core"
    )
    allowed_clients: list[str] = Field(
        ["ahanroba-api", "ahanroba-agent"],
        description="Service clients allowed to call this service",
    )
    cache_ttl_s: int = Field(300, description="Seconds a search session stays pageable")
    candidate_pool: int = Field(
        300, description="Candidates fetched from each retriever before fusion"
    )
    rerank_top: int = Field(50, description="Fused candidates sent to the reranker")
    explain_top: int = Field(5, description="Results explained by the AI synchronously")
    explain_deadline_s: float = Field(
        2.0,
        description="Deadline for AI explanations before falling back to field reasons; "
        "late ones finish in the background and are cached",
    )
    parse_deadline_s: float = Field(
        4.0,
        description="Deadline for AI query parsing before falling back to rules; "
        "a late parse finishes in the background and is cached",
    )
    vector_deadline_s: float = Field(
        2.0,
        description="Deadline for the query embedding and the rerank before searching "
        "with BM25 and fused order only",
    )
    ai_cache_ttl_s: int = Field(86400, description="Seconds AI parses and explanations are cached")
    vector_min_score: float = Field(0.12, description="Minimum cosine similarity for a vector hit")
    otel_endpoint: str | None = Field(
        None, description="OTLP gRPC endpoint for traces; tracing is off when unset"
    )
    metrics_port: int | None = Field(
        None, description="Port for the worker's Prometheus endpoint; off when unset"
    )

    @model_validator(mode="after")
    def _index_access(self) -> Self:
        for url in (self.opensearch_url, self.qdrant_url):
            endpoint = urlsplit(url)
            if (
                endpoint.scheme not in {"http", "https"}
                or not endpoint.hostname
                or endpoint.username is not None
                or endpoint.query
                or endpoint.fragment
            ):
                raise ValueError("Use HTTP(S) index URLs without credentials, query or fragment")
        if bool(self.opensearch_username) != bool(self.opensearch_password):
            raise ValueError("Set both OpenSearch username and password or leave both unset")
        if self.opensearch_username and ":" in self.opensearch_username.get_secret_value():
            raise ValueError("OpenSearch username cannot contain a colon")
        return self

    @model_validator(mode="after")
    def production_secrets(self) -> Self:
        refuse_weak(self.env, client_secret=(self.client_secret.get_secret_value(), 16))
        return self


@lru_cache
def get_settings() -> Settings:
    overrides: dict[str, Any] = {}
    return Settings(**overrides)

from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="CORE_", env_file=".env", extra="ignore")

    env: Literal["dev", "test", "staging", "prod"] = Field(
        "dev",
        description="Deployment environment; `prod` hides the interactive docs and the internal job endpoints",
    )
    public_url: str = Field("http://localhost:8090", description="Public origin of Resana Core")
    port: int = Field(8090, description="HTTP port")
    database_url: str = Field(description="Postgres URL of Resana Core")
    secret_key: SecretStr = Field(description="Signing key for sessions and tokens")
    contact_hash_key: SecretStr = Field(
        description="Keyed-hash secret for contact values; must match Core and every Ahanroba service"
    )
    kafka_bootstrap: str = Field(description="Kafka or Redpanda bootstrap servers")
    clients_file: Path | None = Field(
        None, description="YAML file of OAuth clients synced on migrate"
    )
    access_token_ttl_s: int = Field(900, description="Access token lifetime in seconds")
    refresh_token_ttl_s: int = Field(
        30 * 24 * 3600, description="Refresh token lifetime in seconds"
    )
    refresh_reuse_grace_s: int = Field(
        30, description="Seconds a rotated refresh token is still accepted"
    )
    session_ttl_s: int = Field(14 * 24 * 3600, description="Browser session lifetime in seconds")
    service_token_ttl_s: int = Field(
        3600, description="Client-credentials token lifetime in seconds"
    )
    secure_cookies: bool = Field(False, description="Mark cookies Secure and send HSTS")
    allow_signup: bool = Field(True, description="Allow self-service sign-up")
    smtp_host: str | None = Field(None, description="SMTP relay host for outbound mail")
    smtp_port: int = Field(587, description="SMTP relay port")
    smtp_username: str | None = Field(None, description="SMTP user")
    smtp_password: SecretStr | None = Field(None, description="SMTP password")
    smtp_starttls: bool = Field(True, description="Use STARTTLS with the relay")
    smtp_tls: bool = Field(False, description="Use implicit TLS with the relay")
    mail_from: str = Field("Resana <no-reply@resana.local>", description="Default From address")
    inbound_domain: str = Field("reply.resana.local", description="Domain of reply-to addresses")
    inbound_host: str = Field(
        "0.0.0.0", description="Bind address of the inbound SMTP listener in the worker"
    )
    inbound_port: int = Field(2525, description="Port of the inbound SMTP listener in the worker")
    kavenegar_api_key: SecretStr | None = Field(None, description="Kavenegar API key for SMS")
    kavenegar_sender: str | None = Field(None, description="Kavenegar sender line")
    kavenegar_url: str = Field("https://api.kavenegar.com/v1", description="Kavenegar API base URL")
    sms_webhook_secret: SecretStr | None = Field(
        None, description="Shared secret of the SMS delivery webhook"
    )
    clamav_host: str | None = Field(
        None, description="ClamAV host for file scanning; scanning is off when unset"
    )
    clamav_port: int = Field(3310, description="ClamAV port")
    ai_provider: Literal["none", "anthropic", "openai"] = Field(
        "none", description="AI provider: none, anthropic or an OpenAI-compatible endpoint"
    )
    anthropic_api_key: SecretStr | None = Field(None, description="Anthropic API key")
    openai_base_url: str | None = Field(
        None, description="Base URL of the OpenAI-compatible endpoint, for example OpenRouter"
    )
    openai_api_key: SecretStr | None = Field(
        None, description="API key of the OpenAI-compatible endpoint"
    )
    ai_model_fast: str = Field(
        "", description="Model for fast prompts; required when an AI provider is set"
    )
    ai_model_smart: str = Field(
        "", description="Model for planning prompts; required when an AI provider is set"
    )
    ai_fallback_models: list[str] = Field(
        [], description="Fallback models tried in order by the provider"
    )
    ai_extra_body: dict[str, Any] = Field(
        {}, description="Extra JSON merged into every provider request"
    )
    ai_free_models_only: bool = Field(
        False, description="Refuse any model id without the :free suffix"
    )
    ai_max_retries: int = Field(3, description="Attempts on transient provider errors")
    ai_app_name: str = Field("Resana", description="Application name sent to the provider")
    ai_app_url: str = Field("https://resana.ai", description="Application URL sent to the provider")
    ai_timeout_s: float = Field(60.0, description="Provider request timeout in seconds")
    ai_cost_per_mtok_in_irr: int = Field(
        0, description="Input cost per million tokens in rials for metering"
    )
    ai_cost_per_mtok_out_irr: int = Field(
        0, description="Output cost per million tokens in rials for metering"
    )
    embeddings_model: str = Field(
        "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
        description="Local fastembed model for embeddings and reranking",
    )
    model_cache_dir: Path = Field(
        Path(".cache/models"), description="Cache directory of downloaded models"
    )
    prompts_dir: Path = Field(Path("prompts"), description="Directory of prompt YAML files")
    time_zone: str = Field("Asia/Tehran", description="Time zone of schedules and send windows")
    scheduler_interval_s: float = Field(5.0, description="Seconds between scheduler ticks")
    outbox_interval_s: float = Field(0.5, description="Seconds between outbox relay polls")
    product_url: str | None = Field(
        "http://localhost:3000", description="Default product URL used in Core emails"
    )
    otel_endpoint: str | None = Field(
        None, description="OTLP gRPC endpoint for traces; tracing is off when unset"
    )


@lru_cache
def get_settings() -> Settings:
    overrides: dict[str, Any] = {}
    return Settings(**overrides)

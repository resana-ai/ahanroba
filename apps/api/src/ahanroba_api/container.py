from dataclasses import dataclass, field
from typing import Any, cast

import httpx
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from ahanroba_api.services.storage import Storage
from ahanroba_api.settings import Settings
from ahanroba_common.auth import JwtVerifier, ServiceTokenProvider
from ahanroba_common.bus import EventBus
from ahanroba_common.crypto import ContactCipher
from ahanroba_common.platform import PlatformClient, TokenProvider
from ahanroba_common.spare import OwnStore, Spare, shared


@dataclass
class SearchClient:
    base_url: str
    tokens: TokenProvider
    transport: httpx.AsyncBaseTransport | None = None
    _client: httpx.AsyncClient | None = field(default=None, init=False)

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url, transport=self.transport, timeout=15
            )
        return self._client

    async def post(self, path: str, payload: dict[str, Any]) -> httpx.Response:
        token = await self.tokens.token()
        return await self._http().post(
            path, json=payload, headers={"Authorization": f"Bearer {token}"}
        )

    async def get(self, path: str, params: dict[str, Any] | None = None) -> httpx.Response:
        token = await self.tokens.token()
        return await self._http().get(
            path, params=params, headers={"Authorization": f"Bearer {token}"}
        )

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()


@dataclass
class Services:
    settings: Settings
    engine: AsyncEngine | None
    sessionmaker: async_sessionmaker[AsyncSession]
    redis: Redis
    platform: PlatformClient
    bus: EventBus
    cipher: ContactCipher
    hash_key: bytes
    storage: Storage
    search: SearchClient
    user_verifier: JwtVerifier
    service_verifier: JwtVerifier
    gateway_verifier: JwtVerifier | None = None

    async def aclose(self) -> None:
        await self.platform.aclose()
        await self.search.aclose()
        await self.bus.close()
        await shared(self.redis).aclose()
        if self.engine is not None:
            await self.engine.dispose()


def build_services(settings: Settings) -> Services:
    from ahanroba_api.db import create_sessionmaker
    from ahanroba_api.services import gateway
    from ahanroba_common.bus import KafkaBus

    engine, sessionmaker = create_sessionmaker(
        settings.database_url,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
    )
    tokens = ServiceTokenProvider(
        settings.platform_token_url,
        settings.platform_client_id,
        settings.platform_client_secret.get_secret_value(),
    )
    bus: EventBus = KafkaBus(settings.kafka_bootstrap)
    return Services(
        settings=settings,
        engine=engine,
        sessionmaker=sessionmaker,
        redis=cast(
            Redis,
            Spare(
                Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2),
                OwnStore(),
            ),
        ),
        platform=PlatformClient(settings.platform_api_url, tokens),
        bus=bus,
        cipher=ContactCipher.from_b64(settings.contact_master_key.get_secret_value()),
        hash_key=settings.contact_hash_key.get_secret_value().encode(),
        storage=Storage.create(
            bucket=settings.s3_bucket,
            endpoint=settings.s3_endpoint,
            public_endpoint=settings.s3_public_endpoint,
            access_key=settings.s3_access_key.get_secret_value(),
            secret_key=settings.s3_secret_key.get_secret_value(),
            region=settings.s3_region,
        ),
        search=SearchClient(settings.search_url, tokens),
        user_verifier=JwtVerifier(
            settings.oidc_jwks_url, settings.oidc_issuer, settings.oidc_audience
        ),
        service_verifier=JwtVerifier(
            settings.oidc_jwks_url, settings.oidc_issuer, settings.internal_audience
        ),
        gateway_verifier=gateway.verifier(settings),
    )

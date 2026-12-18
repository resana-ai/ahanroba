from dataclasses import dataclass
from typing import cast

from redis.asyncio import Redis

from ahanroba_common.auth import JwtVerifier, ServiceTokenProvider
from ahanroba_common.internal import InternalApi
from ahanroba_common.platform import PlatformClient
from ahanroba_common.spare import OwnStore, Spare, shared
from ahanroba_search.index.base import TalentIndex
from ahanroba_search.index.opensearch import OpenSearchQdrantIndex
from ahanroba_search.settings import Settings


@dataclass
class Services:
    settings: Settings
    index: TalentIndex
    platform: PlatformClient
    api: InternalApi
    redis: Redis
    verifier: JwtVerifier

    async def aclose(self) -> None:
        await self.platform.aclose()
        await self.api.aclose()
        await self.index.close()
        await shared(self.redis).aclose()


def build_index(settings: Settings) -> TalentIndex:
    return OpenSearchQdrantIndex(
        settings.opensearch_url,
        settings.opensearch_index,
        settings.qdrant_url,
        settings.qdrant_collection,
        opensearch_auth=(
            (
                settings.opensearch_username.get_secret_value(),
                settings.opensearch_password.get_secret_value(),
            )
            if settings.opensearch_username and settings.opensearch_password
            else None
        ),
        qdrant_api_key=(
            settings.qdrant_api_key.get_secret_value() if settings.qdrant_api_key else None
        ),
    )


def build_services(settings: Settings) -> Services:
    tokens = ServiceTokenProvider(
        settings.platform_token_url, settings.client_id, settings.client_secret.get_secret_value()
    )
    return Services(
        settings=settings,
        index=build_index(settings),
        platform=PlatformClient(settings.platform_api_url, tokens),
        api=InternalApi(settings.api_internal_url, tokens),
        redis=cast(
            Redis,
            Spare(
                Redis.from_url(settings.redis_url, socket_connect_timeout=2, socket_timeout=2),
                OwnStore(),
            ),
        ),
        verifier=JwtVerifier(
            settings.oidc_jwks_url, settings.oidc_issuer, settings.internal_audience
        ),
    )

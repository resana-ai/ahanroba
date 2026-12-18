from dataclasses import dataclass

from ahanroba_common.auth import ServiceTokenProvider
from ahanroba_common.internal import InternalApi
from ahanroba_common.platform import PlatformClient
from ahanroba_import.settings import Settings
from ahanroba_import.storage import Storage


@dataclass
class Services:
    settings: Settings
    platform: PlatformClient
    api: InternalApi
    storage: Storage
    hash_key: bytes

    async def aclose(self) -> None:
        await self.platform.aclose()
        await self.api.aclose()


def build_services(settings: Settings) -> Services:
    tokens = ServiceTokenProvider(
        settings.platform_token_url, settings.client_id, settings.client_secret.get_secret_value()
    )
    return Services(
        settings=settings,
        platform=PlatformClient(settings.platform_api_url, tokens, ai_timeout=60),
        api=InternalApi(settings.api_internal_url, tokens),
        storage=Storage.create(
            bucket=settings.s3_bucket,
            endpoint=settings.s3_endpoint,
            access_key=settings.s3_access_key.get_secret_value(),
            secret_key=settings.s3_secret_key.get_secret_value(),
            region=settings.s3_region,
        ),
        hash_key=settings.contact_hash_key.get_secret_value().encode(),
    )

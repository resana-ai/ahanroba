from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from ahanroba_agent.db import create_sessionmaker
from ahanroba_agent.settings import Settings
from ahanroba_common.auth import ServiceTokenProvider
from ahanroba_common.internal import InternalApi
from ahanroba_common.platform import PlatformClient


@dataclass
class Services:
    settings: Settings
    platform: PlatformClient
    api: InternalApi
    search: InternalApi
    engine: AsyncEngine | None
    sessionmaker: async_sessionmaker[AsyncSession]

    async def aclose(self) -> None:
        await self.platform.aclose()
        await self.api.aclose()
        await self.search.aclose()
        if self.engine is not None:
            await self.engine.dispose()


def build_services(settings: Settings) -> Services:
    tokens = ServiceTokenProvider(
        settings.platform_token_url, settings.client_id, settings.client_secret.get_secret_value()
    )
    engine, sessionmaker = create_sessionmaker(settings.database_url)
    return Services(
        settings=settings,
        platform=PlatformClient(settings.platform_api_url, tokens, ai_timeout=60),
        api=InternalApi(settings.api_internal_url, tokens),
        search=InternalApi(settings.search_internal_url, tokens, timeout=60),
        engine=engine,
        sessionmaker=sessionmaker,
    )

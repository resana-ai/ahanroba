from dataclasses import dataclass
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from resana_core.ai.embeddings import LocalEmbedder
from resana_core.ai.gateway import Gateway, build_provider
from resana_core.ai.prompts import PromptRegistry
from resana_core.db import create_sessionmaker
from resana_core.keys import KeyRing
from resana_core.security import ContactHasher, SecretBox
from resana_core.services.clamav import ClamAV
from resana_core.services.mailer import Mailer
from resana_core.services.sms import Kavenegar
from resana_core.settings import Settings


@dataclass
class Services:
    settings: Settings
    engine: AsyncEngine
    sessionmaker: async_sessionmaker[AsyncSession]
    box: SecretBox
    hasher: ContactHasher
    keys: KeyRing
    mailer: Mailer
    sms: Kavenegar
    clamav: ClamAV
    ai: Gateway
    embedder: LocalEmbedder

    async def aclose(self) -> None:
        await self.ai.aclose()
        await self.sms.aclose()
        await self.engine.dispose()


def resolve_prompts_dir(settings: Settings) -> Path:
    path = settings.prompts_dir
    if path.is_absolute() or path.exists():
        return path
    for parent in Path(__file__).resolve().parents:
        candidate = parent / path
        if candidate.exists():
            return candidate
    return path


async def build_services(settings: Settings) -> Services:
    engine, sessionmaker = create_sessionmaker(settings.database_url)
    box = SecretBox(settings.secret_key.get_secret_value())
    keys = KeyRing(settings.public_url, box)
    await keys.load(sessionmaker)
    registry = PromptRegistry(resolve_prompts_dir(settings))
    return Services(
        settings=settings,
        engine=engine,
        sessionmaker=sessionmaker,
        box=box,
        hasher=ContactHasher(settings.contact_hash_key.get_secret_value()),
        keys=keys,
        mailer=Mailer(settings),
        sms=Kavenegar(settings),
        clamav=ClamAV(settings.clamav_host, settings.clamav_port),
        ai=Gateway(settings, registry, build_provider(settings), sessionmaker),
        embedder=LocalEmbedder(settings.embeddings_model, settings.model_cache_dir),
    )

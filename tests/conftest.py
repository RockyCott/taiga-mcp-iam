from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import httpx
import pytest
from cryptography.fernet import Fernet

from taiga_mcp.application.services import ApplicationServices
from taiga_mcp.config.settings import Settings
from taiga_mcp.infrastructure.persistence.database import Database
from taiga_mcp.infrastructure.persistence.models import Base
from taiga_mcp.infrastructure.security.crypto import CredentialCipher


@pytest.fixture
def fernet_key() -> str:
    return Fernet.generate_key().decode()


@pytest.fixture
def settings(tmp_path: Path, fernet_key: str) -> Settings:
    return Settings(
        environment="test",
        auth_required=False,
        public_base_url="http://testserver",
        database_url=f"sqlite+aiosqlite:///{tmp_path / 'test.db'}",
        taiga_base_url="https://taiga.example/api/v1",
        taiga_web_url="https://taiga.example",
        encryption_keys=fernet_key,
        required_scopes=["taiga:read"],
    )


@pytest.fixture
async def database(settings: Settings) -> AsyncIterator[Database]:
    database = Database(settings.database_url)
    async with database.engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    yield database
    await database.close()


@pytest.fixture
async def services(settings: Settings, database: Database) -> AsyncIterator[ApplicationServices]:
    http = httpx.AsyncClient(timeout=5)
    service = ApplicationServices(
        settings=settings,
        database=database,
        cipher=CredentialCipher(settings.encryption_keys.get_secret_value()),
        http=http,
    )
    yield service
    await http.aclose()

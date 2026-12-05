import os
from pathlib import Path

import pytest
from cryptography.fernet import Fernet

from google_documentation_agent.config import get_settings
from google_documentation_agent.db import close_database, init_database, reset_database_for_tests


@pytest.fixture
async def database(tmp_path: Path):
    database_path = tmp_path / "handler.sqlite3"
    os.environ["ENVIRONMENT"] = "local"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{database_path}"
    os.environ["DCR_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    os.environ["DCR_EXPECTED_AUDIENCE"] = "https://documentation-agent.example.com"
    os.environ["PUBSUB_AUDIENCE"] = "https://handler.example.com/pubsub"
    os.environ["GOOGLE_CLOUD_PROJECT"] = "test-project"
    os.environ["GMA_CLIENT_ID"] = "gma-client"
    os.environ["GMA_CLIENT_SECRET"] = "gma-secret"

    get_settings.cache_clear()
    reset_database_for_tests()
    await init_database(max_retries=1, retry_delay=0)
    try:
        yield database_path
    finally:
        await close_database()
        get_settings.cache_clear()

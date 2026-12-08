import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio

# Настройки до импорта приложения: отдельная SQLite-база, без демо-истории и SMTP
TMP = Path(__file__).resolve().parent / ".tmp"
TMP.mkdir(exist_ok=True)
os.environ.update({
    "DATABASE_URL": f"sqlite+aiosqlite:///{TMP / 'test.db'}",
    "DATA_DIR": str(TMP),
    "API_KEY": "test-key",
    "DEMO_SEED": "false",
    "SMTP_MOCK_PORT": "0",
    "N8N_INTERNAL_URL": "http://127.0.0.1:9",  # n8n в тестах нет
})
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app import db  # noqa: E402
from app.main import create_app  # noqa: E402

KEY = {"X-Api-Key": "test-key"}


@pytest_asyncio.fixture
async def client():
    db_file = TMP / "test.db"
    if db_file.exists():
        db_file.unlink()
    await db.reset_engine()
    await db.create_all()
    app = create_app()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as c:
        yield c
    await db.reset_engine()


@pytest.fixture
def key():
    return KEY

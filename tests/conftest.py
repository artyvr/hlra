from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TEST_DB = ROOT / "data" / "test_hlra.db"
TEST_DB.parent.mkdir(parents=True, exist_ok=True)

# Set before any app module is imported: settings and the DB engine are cached at import time.
os.environ["HLRA_DATABASE_URL"] = f"sqlite+aiosqlite:///{TEST_DB}"
os.environ["HLRA_SECRET_KEY"] = "test-secret-key"
os.environ["HLRA_ADMIN_USERNAME"] = "admin"
os.environ["HLRA_ADMIN_PASSWORD"] = "admin"


@pytest.fixture(autouse=True)
def isolated_database():
    """Give every test a clean database; lifespan bootstraps admin on TestClient entry."""
    from sqlalchemy import delete

    from app.db import SessionLocal, init_db
    from app.models import Connection, User

    async def _reset() -> None:
        await init_db()
        async with SessionLocal() as db:
            await db.execute(delete(Connection))
            await db.execute(delete(User))
            await db.commit()

    asyncio.run(_reset())
    yield

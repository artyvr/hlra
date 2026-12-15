from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root is importable
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Use an isolated DB for tests before importing the app.
TEST_DB = ROOT / "data" / "test_hlra.db"
if TEST_DB.exists():
    TEST_DB.unlink()
os.environ.setdefault("HLRA_DATABASE_URL", f"sqlite+aiosqlite:///{TEST_DB}")
os.environ.setdefault("HLRA_SECRET_KEY", "test-secret-key")
os.environ.setdefault("HLRA_ADMIN_USERNAME", "admin")
os.environ.setdefault("HLRA_ADMIN_PASSWORD", "admin")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


def test_settings_read_hlra_prefixed_env(monkeypatch):
    from app.config import Settings

    monkeypatch.setenv("HLRA_GUACD_HOST", "guacd")
    monkeypatch.setenv("HLRA_GUACD_PORT", "4822")
    settings = Settings()
    assert settings.guacd_host == "guacd"
    assert settings.guacd_port == 4822


def test_healthz():
    with TestClient(app) as client:
        r = client.get("/healthz")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"


def test_login_page_renders():
    with TestClient(app) as client:
        r = client.get("/login")
        assert r.status_code == 200
        assert "HLRA" in r.text


def test_login_and_create_connection():
    with TestClient(app) as client:
        # login with bootstrapped admin
        r = client.post(
            "/login",
            data={"username": "admin", "password": "admin"},
            follow_redirects=False,
        )
        assert r.status_code == 303
        assert "hlra_session" in client.cookies

        # ensure clean state
        existing = client.get("/api/connections").json().get("items", [])
        for item in existing:
            client.post(f"/api/connections/{item['id']}/delete")

        # create connection
        r = client.post(
            "/api/connections",
            data={
                "name": "Test SSH",
                "protocol": "ssh",
                "host": "127.0.0.1",
                "port": "22",
                "username": "root",
                "password": "secret",
                "notes": "test",
            },
            headers={"accept": "application/json"},
        )
        assert r.status_code == 200
        data = r.json()
        assert data["name"] == "Test SSH"
        assert data["protocol"] == "ssh"
        assert data["has_password"] is True

        # list
        r = client.get("/api/connections")
        assert r.status_code == 200
        items = r.json()["items"]
        assert len(items) == 1
        assert items[0]["name"] == "Test SSH"

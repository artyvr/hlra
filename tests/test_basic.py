from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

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

    monkeypatch.setenv("HLRA_RDP_FREERDP_BIN", "xfreerdp3")
    monkeypatch.setenv("HLRA_RDP_DISPLAY_MIN", "100")
    monkeypatch.setenv("HLRA_RDP_DISPLAY_MAX", "150")
    settings = Settings()
    assert settings.rdp_freerdp_bin == "xfreerdp3"
    assert (settings.rdp_display_min, settings.rdp_display_max) == (100, 150)


def test_healthz():
    with TestClient(app) as client:
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"


def test_login_page_renders():
    with TestClient(app) as client:
        response = client.get("/login")
        assert response.status_code == 200
        assert "HLRA" in response.text


def test_login_and_create_connection():
    with TestClient(app) as client:
        response = client.post(
            "/login",
            data={"username": "admin", "password": "admin"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "hlra_session" in client.cookies

        for item in client.get("/api/connections").json()["items"]:
            client.post(f"/api/connections/{item['id']}/delete")

        response = client.post(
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
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Test SSH"
        assert data["protocol"] == "ssh"
        assert data["has_password"] is True

        response = client.get("/api/connections")
        assert response.status_code == 200
        items = response.json()["items"]
        assert len(items) == 1
        assert items[0]["name"] == "Test SSH"

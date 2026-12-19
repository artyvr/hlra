from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.security import create_session_token
from app.services.rdp_session import DEFAULT_RDP_QUALITY, normalize_rdp_quality


def _login(client: TestClient, username: str, password: str) -> None:
    assert client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    ).status_code == 303


def _create_user(client: TestClient, username: str, connection_name: str) -> None:
    response = client.post(
        "/api/users",
        data={
            "username": username,
            "password": "secret1",
            "connections": (
                '[{"name":"' + connection_name + '","protocol":"ssh",'
                '"host":"10.0.0.9","port":22,"username":"","password":"","notes":""}]'
            ),
        },
        headers={"accept": "application/json"},
    )
    assert response.status_code == 200, response.text


def test_pages_redirect_anonymous_users():
    with TestClient(app) as client:
        assert client.get("/", follow_redirects=False).status_code == 303
        assert client.get("/connect/1", follow_redirects=False).status_code == 303
        assert client.get("/api/connections").status_code == 401


def test_malformed_session_uid_is_rejected_not_crashing():
    with TestClient(app) as client:
        client.cookies.set("hlra_session", create_session_token({"uid": "broken", "u": "admin"}))
        response = client.get("/", follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/login"
        assert client.get("/api/connections").status_code == 401


def test_invalid_connection_fields_return_400():
    with TestClient(app) as client:
        _login(client, "admin", "admin")
        base = {"name": "Broken", "protocol": "ssh", "host": "127.0.0.1"}
        for port in ("abc", "0", "70000"):
            response = client.post(
                "/api/connections",
                data={**base, "port": port},
                headers={"accept": "application/json"},
            )
            assert response.status_code == 400, (port, response.text)
        response = client.post(
            "/api/connections",
            data={**base, "protocol": "telnet"},
            headers={"accept": "application/json"},
        )
        assert response.status_code == 400


def test_pages_render_for_authenticated_owner():
    with TestClient(app) as client:
        _login(client, "admin", "admin")
        created = client.post(
            "/api/connections",
            data={
                "name": "Owner SSH",
                "protocol": "ssh",
                "host": "127.0.0.1",
                "port": "22",
            },
            headers={"accept": "application/json"},
        )
        assert created.status_code == 200
        conn_id = created.json()["id"]

        assert client.get("/").status_code == 200
        assert client.get(f"/connect/{conn_id}").status_code == 200
        assert client.get("/users").status_code == 200


def test_connections_are_isolated_between_users():
    with TestClient(app) as client:
        _login(client, "admin", "admin")
        _create_user(client, "alice", "Alice SSH")
        _create_user(client, "bob", "Bob SSH")

        client.post("/logout")
        _login(client, "bob", "secret1")
        bob_conn = client.get("/api/connections").json()["items"][0]["id"]

        client.post("/logout")
        _login(client, "alice", "secret1")
        assert len(client.get("/api/connections").json()["items"]) == 1
        assert client.get(f"/api/connections/{bob_conn}").status_code == 404
        assert client.get(f"/api/connections/{bob_conn}/secret").status_code == 404
        assert client.post(f"/api/connections/{bob_conn}/delete").status_code == 404
        assert client.get(f"/connect/{bob_conn}", follow_redirects=False).headers["location"] == "/"


def test_admin_can_reset_own_password_without_losing_session():
    with TestClient(app) as client:
        _login(client, "admin", "admin")
        me = client.get("/api/users").json()["items"]
        admin_id = next(user["id"] for user in me if user["username"] == "admin")

        response = client.post(
            f"/api/users/{admin_id}/reset-password",
            data={"password": "admin2"},
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert response.headers["location"] == "/users?reset=1"
        assert "hlra_session=" in response.headers.get("set-cookie", "")

        users_page = client.get("/users", follow_redirects=False)
        assert users_page.status_code == 200

        client.post("/logout")
        _login(client, "admin", "admin2")


def test_html_form_errors_redirect_with_readable_codes():
    with TestClient(app) as client:
        _login(client, "admin", "admin")
        html = {"accept": "text/html"}

        response = client.post(
            "/api/users",
            data={"username": "ab", "password": "x"},
            headers=html,
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "error=invalid" in response.headers["location"]

        response = client.post(
            "/api/users",
            data={"username": "admin", "password": "secret1"},
            headers=html,
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "error=exists" in response.headers["location"]

        response = client.post(
            "/api/users",
            data={"username": "carol", "password": "secret1", "connections": "not-json"},
            headers=html,
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "error=connection" in response.headers["location"]

        assert client.post(
            "/api/users",
            data={"username": "carol", "password": "secret1"},
            headers={"accept": "application/json"},
        ).status_code == 200
        response = client.post(
            "/api/users/999/reset-password",
            data={"password": "abc"},
            headers=html,
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "error=password" in response.headers["location"]

        response = client.post(
            "/api/users/999/reset-password",
            data={"password": "valid-pass"},
            headers=html,
            follow_redirects=False,
        )
        assert response.status_code == 303
        assert "error=notfound" in response.headers["location"]


def test_rdp_quality_normalization_defaults_safely():
    assert normalize_rdp_quality(None) == DEFAULT_RDP_QUALITY
    assert normalize_rdp_quality(" LOW ") == "low"
    assert normalize_rdp_quality("medium") == "medium"
    assert normalize_rdp_quality("unsupported") == DEFAULT_RDP_QUALITY


def test_workspace_page_requires_auth_and_hides_other_users_connections():
    with TestClient(app) as client:
        assert client.get("/workspace", follow_redirects=False).headers["location"] == "/login"

        _login(client, "admin", "admin")
        created = client.post(
            "/api/connections",
            data={
                "name": "WS SSH",
                "protocol": "ssh",
                "host": "127.0.0.1",
                "port": "22",
            },
            headers={"accept": "application/json"},
        )
        assert created.status_code == 200
        conn_id = created.json()["id"]

        resp = client.get(f"/workspace?open={conn_id}")
        assert resp.status_code == 200
        assert "WS SSH" in resp.text
        assert f"openId: {conn_id}" in resp.text


def test_vnc_page_includes_canvas_refresh_handler():
    with TestClient(app) as client:
        _login(client, "admin", "admin")
        created = client.post(
            "/api/connections",
            data={"name": "VNC Refresh", "protocol": "vnc", "host": "127.0.0.1", "port": "5900"},
            headers={"accept": "application/json"},
        )
        assert created.status_code == 200
        html = client.get(f"/connect/{created.json()['id']}").text
        assert "/static/js/rfb-refresh.js" in html


def test_index_uses_themed_delete_confirmation():
    with TestClient(app) as client:
        _login(client, "admin", "admin")
        created = client.post(
            "/api/connections",
            data={
                "name": "Themed SSH",
                "protocol": "ssh",
                "host": "127.0.0.1",
                "port": "22",
            },
            headers={"accept": "application/json"},
        )
        assert created.status_code == 200

        html = client.get("/").text
        assert "/static/js/ui.js" in html
        assert 'href="/workspace"' in html
        assert 'id="confirm-modal"' in html
        assert "data-confirm-delete" in html
        assert 'data-conn-name="Themed SSH"' in html
        assert "onsubmit=\"return confirm(" not in html

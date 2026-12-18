from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app


def _login(client: TestClient, username: str = "admin", password: str = "admin") -> None:
    response = client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_admin_can_create_user_with_connections_and_reset_password():
    with TestClient(app) as client:
        _login(client)

        response = client.post(
            "/api/users",
            data={
                "username": "alice",
                "password": "secret1",
                "connections": (
                    '[{"name":"Alice SSH","protocol":"ssh","host":"10.0.0.5",'
                    '"port":22,"username":"root","password":"s3cret","notes":""}]'
                ),
            },
            headers={"accept": "application/json"},
        )
        assert response.status_code == 200, response.text
        data = response.json()
        assert data["username"] == "alice"
        assert data["is_admin"] is False
        assert data["connections_count"] == 1

        response = client.get("/api/users")
        assert response.status_code == 200
        assert any(u["username"] == "alice" for u in response.json()["items"])

        # New user sees only their own connection.
        client.post("/logout")
        _login(client, "alice", "secret1")
        alice_token = client.cookies.get("hlra_session")
        items = client.get("/api/connections").json()["items"]
        assert len(items) == 1
        assert items[0]["name"] == "Alice SSH"

        # Admin resets the password.
        client.post("/logout")
        _login(client)
        users = client.get("/api/users").json()["items"]
        target = next(u for u in users if u["username"] == "alice")
        response = client.post(
            f"/api/users/{target['id']}/reset-password",
            data={"password": "newpass2"},
            headers={"accept": "application/json"},
        )
        assert response.status_code == 200

        # Existing sessions are invalidated by the password reset.
        old_client = TestClient(app)
        old_client.cookies.set("hlra_session", alice_token)
        assert old_client.get("/api/connections").status_code == 401

        client.post("/logout")
        old_login = client.post("/login", data={"username": "alice", "password": "secret1"})
        assert old_login.status_code == 401
        _login(client, "alice", "newpass2")


def test_non_admin_cannot_manage_users():
    with TestClient(app) as client:
        _login(client)
        assert client.post(
            "/api/users",
            data={"username": "bob", "password": "secret1"},
            headers={"accept": "application/json"},
        ).status_code == 200

        client.post("/logout")
        _login(client, "bob", "secret1")
        assert client.get("/api/users").status_code == 403
        assert client.get("/users").status_code == 403
        assert client.post("/api/users", data={"username": "x", "password": "x"}).status_code == 403
        assert client.post(
            "/api/users/1/reset-password", data={"password": "x"}
        ).status_code == 403

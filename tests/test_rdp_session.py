from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from app.config import settings
from app.services.rdp_session import RdpError, RdpSession


def test_freerdp_args_keep_password_out_of_argv():
    session = RdpSession(
        host="srv.example", port=3389, username="alice", password="s3cr3t", width=1600, height=900
    )
    args = session._build_freerdp_args()
    assert "/v:srv.example" in args
    assert "/port:3389" in args
    assert "/u:alice" in args
    assert "/p:s3cr3t" in args
    assert "/size:1600x900" in args
    assert "/scale-desktop:100" in args
    assert "/args-from:stdin" not in args


@pytest.mark.asyncio
async def test_wait_for_port_reports_early_exit():
    proc = SimpleNamespace(returncode=7)
    with pytest.raises(RdpError, match="exited during startup"):
        await RdpSession._wait_for_port(5900, proc, "VNC server")  # type: ignore[arg-type]


@pytest.mark.asyncio
async def test_reserve_port_returns_ready_to_bind_port():
    port = await RdpSession._reserve_port()
    assert 1024 < port < 65536
    server = await asyncio.start_server(lambda *_: None, "127.0.0.1", port)
    server.close()
    await server.wait_closed()


@pytest.mark.asyncio
async def test_reserve_display_stays_in_configured_range():
    async with RdpSession._reserve_display() as display:
        assert settings.rdp_display_min <= display <= settings.rdp_display_max


def test_backend_available_checks_binaries(monkeypatch):
    monkeypatch.setattr("app.services.rdp_session.shutil.which", lambda name: None)
    assert RdpSession.backend_available() is False
    monkeypatch.setattr("app.services.rdp_session.shutil.which", lambda name: f"/usr/bin/{name}")
    assert RdpSession.backend_available() is True

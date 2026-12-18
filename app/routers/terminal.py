from __future__ import annotations

import contextlib
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect, WebSocketException
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import Connection, Protocol, User
from app.security import decrypt_secret, read_session_token, session_token_matches_password
from app.services.rdp_session import RdpError, RdpSession, normalize_rdp_quality
from app.services.ssh_bridge import SSHBridge
from app.services.vnc_bridge import VNCBridge

logger = logging.getLogger(__name__)
router = APIRouter()

WS_UNAUTHORIZED = 4401
WS_NOT_FOUND = 4404
WS_UPSTREAM_ERROR = 4405


def _ws_int(websocket: WebSocket, name: str, default: int, minimum: int, maximum: int) -> int:
    raw = websocket.query_params.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise WebSocketException(code=WS_NOT_FOUND, reason=f"Invalid {name}") from exc
    if not minimum <= value <= maximum:
        raise WebSocketException(code=WS_NOT_FOUND, reason=f"Invalid {name}")
    return value


async def _authenticate_websocket(websocket: WebSocket) -> User | None:
    token = websocket.cookies.get(settings.session_cookie_name) or websocket.query_params.get(
        "token"
    )
    if not token:
        return None
    data = read_session_token(token)
    if not data or "uid" not in data:
        return None
    async with SessionLocal() as db:
        result = await db.execute(select(User).where(User.id == int(data["uid"])))
        user = result.scalar_one_or_none()
        if not user or not user.is_active:
            return None
        if not session_token_matches_password(data, user.password_hash):
            return None
        return user


async def _get_connection_for_user(conn_id: int, user_id: int) -> Connection | None:
    async with SessionLocal() as db:
        result = await db.execute(
            select(Connection).where(Connection.id == conn_id, Connection.owner_id == user_id)
        )
        return result.scalar_one_or_none()


async def _resolve_connection(
    websocket: WebSocket, conn_id: int, protocol: Protocol
) -> Connection | None:
    user = await _authenticate_websocket(websocket)
    if not user:
        raise WebSocketException(code=WS_UNAUTHORIZED, reason="Unauthorized")
    conn = await _get_connection_for_user(conn_id, user.id)
    if not conn or conn.protocol != protocol.value:
        raise WebSocketException(code=WS_NOT_FOUND, reason=f"{protocol.value} connection not found")
    return conn


@router.websocket("/ws/ssh/{conn_id}")
async def ssh_ws(websocket: WebSocket, conn_id: int):
    await websocket.accept()
    try:
        conn = await _resolve_connection(websocket, conn_id, Protocol.SSH)
    except WebSocketException as exc:
        await websocket.close(code=exc.code, reason=exc.reason)
        return
    assert conn is not None

    cols = _ws_int(websocket, "cols", 120, 20, 500)
    rows = _ws_int(websocket, "rows", 32, 5, 200)
    bridge = SSHBridge(
        host=conn.host,
        port=conn.port,
        username=conn.username,
        password=decrypt_secret(conn.password_enc),
        cols=cols,
        rows=rows,
    )
    try:
        await bridge.run(websocket)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("SSH bridge failed for connection %s", conn_id)
    finally:
        bridge.close()
        with contextlib.suppress(Exception):
            await websocket.close()


@router.websocket("/ws/vnc/{conn_id}")
async def vnc_ws(websocket: WebSocket, conn_id: int):
    """Raw TCP bridge for VNC (noVNC client)."""
    await websocket.accept()
    try:
        conn = await _resolve_connection(websocket, conn_id, Protocol.VNC)
    except WebSocketException as exc:
        await websocket.close(code=exc.code, reason=exc.reason)
        return
    assert conn is not None

    bridge = VNCBridge(host=conn.host, port=conn.port)
    try:
        await bridge.run(websocket)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("VNC bridge failed for connection %s", conn_id)
        with contextlib.suppress(Exception):
            await websocket.close()


@router.websocket("/ws/rdp/{conn_id}")
async def rdp_ws(websocket: WebSocket, conn_id: int):
    """FreeRDP-backed session bridged to the browser via local VNC."""
    await websocket.accept()
    try:
        conn = await _resolve_connection(websocket, conn_id, Protocol.RDP)
    except WebSocketException as exc:
        await websocket.close(code=exc.code, reason=exc.reason)
        return
    assert conn is not None

    width = _ws_int(websocket, "width", 1280, 320, 4096)
    height = _ws_int(websocket, "height", 720, 200, 2160)
    dpi = _ws_int(websocket, "dpi", 96, 48, 240)
    quality = normalize_rdp_quality(websocket.query_params.get("quality"))

    session = RdpSession(
        host=conn.host,
        port=conn.port,
        username=conn.username,
        password=decrypt_secret(conn.password_enc),
        width=width,
        height=height,
        dpi=dpi,
        quality=quality,
    )
    try:
        vnc_port = await session.start()
    except RdpError as exc:
        logger.warning("RDP session failed for connection %s: %s", conn_id, exc)
        with contextlib.suppress(Exception):
            await websocket.close(code=WS_UPSTREAM_ERROR, reason=str(exc))
        await session.close()
        return

    try:
        await VNCBridge(host="127.0.0.1", port=vnc_port).run(websocket)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("RDP bridge failed for connection %s", conn_id)
        with contextlib.suppress(Exception):
            await websocket.close()
    finally:
        await session.close()

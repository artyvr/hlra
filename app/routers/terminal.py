from __future__ import annotations

from contextlib import suppress

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal
from app.models import Connection, Protocol, User
from app.security import decrypt_secret, read_session_token
from app.services.guacamole import GuacamoleBridge
from app.services.ssh_bridge import SSHBridge
from app.services.vnc_bridge import VNCBridge

router = APIRouter()


async def _authenticate_websocket(websocket: WebSocket) -> User | None:
    token = websocket.cookies.get(settings.session_cookie_name)
    if not token:
        token = websocket.query_params.get("token")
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
        return user


async def _get_connection_for_user(conn_id: int, user_id: int) -> Connection | None:
    async with SessionLocal() as db:
        result = await db.execute(
            select(Connection).where(Connection.id == conn_id, Connection.owner_id == user_id)
        )
        return result.scalar_one_or_none()


@router.websocket("/ws/ssh/{conn_id}")
async def ssh_ws(websocket: WebSocket, conn_id: int):
    await websocket.accept()
    user = await _authenticate_websocket(websocket)
    if not user:
        await websocket.send_json({"type": "error", "message": "Unauthorized"})
        await websocket.close(code=4401)
        return

    conn = await _get_connection_for_user(conn_id, user.id)
    if not conn or conn.protocol != Protocol.SSH.value:
        await websocket.send_json({"type": "error", "message": "SSH connection not found"})
        await websocket.close(code=4404)
        return

    password = decrypt_secret(conn.password_enc)
    cols = int(websocket.query_params.get("cols", "120"))
    rows = int(websocket.query_params.get("rows", "32"))

    bridge = SSHBridge(
        host=conn.host,
        port=conn.port,
        username=conn.username,
        password=password,
        cols=cols,
        rows=rows,
    )
    try:
        await bridge.run(websocket)
    except WebSocketDisconnect:
        bridge.close()
    except Exception:
        bridge.close()
        with suppress(Exception):
            await websocket.close()


@router.websocket("/ws/vnc/{conn_id}")
async def vnc_ws(websocket: WebSocket, conn_id: int):
    """Raw TCP bridge for VNC (used by noVNC when guacd is not configured)."""
    await websocket.accept()
    user = await _authenticate_websocket(websocket)
    if not user:
        await websocket.close(code=4401)
        return

    conn = await _get_connection_for_user(conn_id, user.id)
    if not conn or conn.protocol != Protocol.VNC.value:
        await websocket.close(code=4404)
        return

    bridge = VNCBridge(host=conn.host, port=conn.port)
    try:
        await bridge.run(websocket)
    except WebSocketDisconnect:
        pass
    except Exception:
        with suppress(Exception):
            await websocket.close()


@router.websocket("/ws/guac/{conn_id}")
async def guac_ws(websocket: WebSocket, conn_id: int):
    """
    Guacamole-protocol websocket bridge for RDP/VNC via guacd.
    The frontend uses guacamole-common-js against this endpoint.
    """
    await websocket.accept()
    user = await _authenticate_websocket(websocket)
    if not user:
        await websocket.send_text("5.error,12.Unauthorized,5.4401;")
        await websocket.close(code=4401)
        return

    conn = await _get_connection_for_user(conn_id, user.id)
    if not conn or conn.protocol not in (Protocol.RDP.value, Protocol.VNC.value):
        await websocket.send_text("5.error,9.Not found,5.4404;")
        await websocket.close(code=4404)
        return

    password = decrypt_secret(conn.password_enc)
    width = int(websocket.query_params.get("width", "1280"))
    height = int(websocket.query_params.get("height", "720"))
    dpi = int(websocket.query_params.get("dpi", "96"))

    bridge = GuacamoleBridge(
        protocol=conn.protocol,
        host=conn.host,
        port=conn.port,
        username=conn.username,
        password=password,
        width=width,
        height=height,
        dpi=dpi,
    )
    try:
        await bridge.run(websocket)
    except WebSocketDisconnect:
        pass
    except Exception:
        with suppress(Exception):
            await websocket.close()

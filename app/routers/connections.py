from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.deps import CurrentUser, DbSession
from app.models import Connection, Protocol
from app.security import decrypt_secret, encrypt_secret

router = APIRouter(prefix="/api/connections", tags=["connections"])

DEFAULT_PORTS = {
    Protocol.SSH: 22,
    Protocol.RDP: 3389,
    Protocol.VNC: 5900,
}


def _default_port(protocol: Protocol) -> int:
    return DEFAULT_PORTS[protocol]


def _conn_to_dict(conn: Connection) -> dict:
    return {
        "id": conn.id,
        "name": conn.name,
        "protocol": conn.protocol,
        "host": conn.host,
        "port": conn.port,
        "username": conn.username,
        "notes": conn.notes,
        "has_password": bool(conn.password_enc),
    }


@router.get("")
async def list_connections(user: CurrentUser, db: DbSession):
    result = await db.execute(
        select(Connection).where(Connection.owner_id == user.id).order_by(Connection.name.asc())
    )
    conns = result.scalars().all()
    return {"items": [_conn_to_dict(c) for c in conns]}


@router.post("")
async def create_connection(
    request: Request,
    user: CurrentUser,
    db: DbSession,
    name: Annotated[str, Form()],
    protocol: Annotated[str, Form()],
    host: Annotated[str, Form()],
    port: Annotated[str | None, Form()] = None,
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
):
    try:
        proto = Protocol(protocol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid protocol") from exc

    port_num = int(port) if port else _default_port(proto)
    conn = Connection(
        owner_id=user.id,
        name=name.strip(),
        protocol=proto.value,
        host=host.strip(),
        port=port_num,
        username=username.strip(),
        password_enc=encrypt_secret(password),
        notes=notes.strip(),
    )
    db.add(conn)
    await db.commit()
    await db.refresh(conn)

    if "application/json" in request.headers.get("accept", ""):
        return _conn_to_dict(conn)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{conn_id}")
async def get_connection(conn_id: int, user: CurrentUser, db: DbSession):
    conn = await _get_owned(conn_id, user, db)
    return _conn_to_dict(conn)


@router.post("/{conn_id}")
async def update_connection(
    conn_id: int,
    request: Request,
    user: CurrentUser,
    db: DbSession,
    name: Annotated[str, Form()],
    protocol: Annotated[str, Form()],
    host: Annotated[str, Form()],
    port: Annotated[str | None, Form()] = None,
    username: Annotated[str, Form()] = "",
    password: Annotated[str, Form()] = "",
    notes: Annotated[str, Form()] = "",
):
    conn = await _get_owned(conn_id, user, db)
    try:
        proto = Protocol(protocol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid protocol") from exc

    conn.name = name.strip()
    conn.protocol = proto.value
    conn.host = host.strip()
    conn.port = int(port) if port else _default_port(proto)
    conn.username = username.strip()
    conn.notes = notes.strip()
    # Only update password when a new one is provided.
    if password:
        conn.password_enc = encrypt_secret(password)

    await db.commit()
    await db.refresh(conn)

    if "application/json" in request.headers.get("accept", ""):
        return _conn_to_dict(conn)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{conn_id}/delete")
async def delete_connection(conn_id: int, request: Request, user: CurrentUser, db: DbSession):
    conn = await _get_owned(conn_id, user, db)
    await db.delete(conn)
    await db.commit()
    if "application/json" in request.headers.get("accept", ""):
        return {"ok": True}
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{conn_id}/secret")
async def get_connection_secret(conn_id: int, user: CurrentUser, db: DbSession):
    """
    Return the stored password for use by the browser-side client.
    Only the owner can fetch it (and only over an authenticated session).
    """
    conn = await _get_owned(conn_id, user, db)
    return {"password": decrypt_secret(conn.password_enc)}


async def _get_owned(conn_id: int, user, db: DbSession) -> Connection:
    result = await db.execute(
        select(Connection).where(Connection.id == conn_id, Connection.owner_id == user.id)
    )
    conn = result.scalar_one_or_none()
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    return conn

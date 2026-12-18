from __future__ import annotations

import json
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Connection, Protocol
from app.schemas import ConnectionCreate
from app.security import encrypt_secret

DEFAULT_PORTS: dict[Protocol, int] = {
    Protocol.SSH: 22,
    Protocol.RDP: 3389,
    Protocol.VNC: 5900,
}


def default_port(protocol: Protocol | str) -> int:
    return DEFAULT_PORTS[Protocol(protocol)]


def connection_payload(
    *,
    name: str,
    protocol: str,
    host: str,
    port: str | None,
    username: str,
    password: str,
    notes: str,
) -> ConnectionCreate:
    """Validate form fields with the same rules used for user-provided JSON."""
    try:
        proto = Protocol(protocol)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid protocol") from exc

    port_value: Any = port if port not in (None, "") else default_port(proto)
    try:
        return ConnectionCreate(
            name=name.strip(),
            protocol=proto,
            host=host.strip(),
            port=port_value,
            username=username.strip(),
            password=password,
            notes=notes.strip(),
        )
    except ValidationError as exc:
        raise HTTPException(status_code=400, detail="Invalid connection data") from exc


def build_connection(owner_id: int, payload: ConnectionCreate) -> Connection:
    return Connection(
        owner_id=owner_id,
        name=payload.name,
        protocol=payload.protocol.value,
        host=payload.host,
        port=payload.port,
        username=payload.username,
        password_enc=encrypt_secret(payload.password),
        notes=payload.notes,
    )


def apply_payload(
    connection: Connection, payload: ConnectionCreate, *, update_password: bool
) -> None:
    """Mutate an owned connection from a validated payload."""
    connection.name = payload.name
    connection.protocol = payload.protocol.value
    connection.host = payload.host
    connection.port = payload.port
    connection.username = payload.username
    connection.notes = payload.notes
    if update_password and payload.password:
        connection.password_enc = encrypt_secret(payload.password)


def parse_connections_json(raw: str | None) -> list[ConnectionCreate]:
    """Parse the optional connections JSON submitted when creating a user."""
    try:
        items = json.loads(raw or "[]")
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=400, detail="Invalid connections JSON") from exc
    if not isinstance(items, list):
        raise HTTPException(status_code=400, detail="Invalid connections JSON")

    parsed: list[ConnectionCreate] = []
    try:
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("invalid connection item")
            parsed.append(
                ConnectionCreate(
                    name=str(item.get("name", "")).strip(),
                    protocol=str(item.get("protocol", "")),
                    host=str(item.get("host", "")).strip(),
                    port=int(item.get("port", 0) or 0),
                    username=str(item.get("username", "")).strip(),
                    password=str(item.get("password", "") or ""),
                    notes=str(item.get("notes", "") or "").strip(),
                )
            )
    except (TypeError, ValueError, ValidationError) as exc:
        raise HTTPException(status_code=400, detail="Invalid connection data") from exc
    return parsed


def connection_to_dict(connection: Connection) -> dict:
    return {
        "id": connection.id,
        "name": connection.name,
        "protocol": connection.protocol,
        "host": connection.host,
        "port": connection.port,
        "username": connection.username,
        "notes": connection.notes,
        "has_password": bool(connection.password_enc),
    }


async def list_for_user(db: AsyncSession, user_id: int) -> list[Connection]:
    result = await db.execute(
        select(Connection).where(Connection.owner_id == user_id).order_by(Connection.name.asc())
    )
    return list(result.scalars().all())


async def find_owned(db: AsyncSession, conn_id: int, user_id: int) -> Connection | None:
    result = await db.execute(
        select(Connection).where(Connection.id == conn_id, Connection.owner_id == user_id)
    )
    return result.scalar_one_or_none()


async def get_owned(db: AsyncSession, conn_id: int, user_id: int) -> Connection:
    conn = await find_owned(db, conn_id, user_id)
    if not conn:
        raise HTTPException(status_code=404, detail="Connection not found")
    return conn

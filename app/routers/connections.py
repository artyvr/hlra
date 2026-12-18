from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import RedirectResponse

from app.deps import CurrentUser, DbSession
from app.http_utils import wants_json
from app.security import decrypt_secret
from app.services.connection_service import (
    apply_payload,
    build_connection,
    connection_payload,
    connection_to_dict,
    get_owned,
    list_for_user,
)

router = APIRouter(prefix="/api/connections", tags=["connections"])


@router.get("")
async def list_connections(user: CurrentUser, db: DbSession):
    conns = await list_for_user(db, user.id)
    return {"items": [connection_to_dict(conn) for conn in conns]}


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
    payload = connection_payload(
        name=name,
        protocol=protocol,
        host=host,
        port=port,
        username=username,
        password=password,
        notes=notes,
    )
    conn = build_connection(user.id, payload)
    db.add(conn)
    await db.commit()
    await db.refresh(conn)

    if wants_json(request):
        return connection_to_dict(conn)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{conn_id}")
async def get_connection(conn_id: int, user: CurrentUser, db: DbSession):
    conn = await get_owned(db, conn_id, user.id)
    return connection_to_dict(conn)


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
    conn = await get_owned(db, conn_id, user.id)
    payload = connection_payload(
        name=name,
        protocol=protocol,
        host=host,
        port=port,
        username=username,
        password=password,
        notes=notes,
    )
    apply_payload(conn, payload, update_password=True)

    await db.commit()
    await db.refresh(conn)

    if wants_json(request):
        return connection_to_dict(conn)
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{conn_id}/delete")
async def delete_connection(conn_id: int, request: Request, user: CurrentUser, db: DbSession):
    conn = await get_owned(db, conn_id, user.id)
    await db.delete(conn)
    await db.commit()
    if wants_json(request):
        return {"ok": True}
    return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/{conn_id}/secret")
async def get_connection_secret(conn_id: int, user: CurrentUser, db: DbSession):
    """Return the stored password for the browser-side client; owner only."""
    conn = await get_owned(db, conn_id, user.id)
    return {"password": decrypt_secret(conn.password_enc)}

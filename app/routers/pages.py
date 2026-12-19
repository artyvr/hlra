from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select

from app.deps import AdminUser, DbSession, OptionalUser
from app.models import Connection, User
from app.services.connection_service import find_owned, list_for_user
from app.services.rdp_session import DEFAULT_RDP_QUALITY, RdpSession

BASE_DIR = Path(__file__).resolve().parents[2]
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))

router = APIRouter()


@router.get("/login")
async def login_page(request: Request, db: DbSession):
    count = (await db.execute(select(func.count(User.id)))).scalar_one()
    return templates.TemplateResponse(
        request,
        "login.html",
        {"request": request, "setup_mode": count == 0, "error": request.query_params.get("error")},
    )


@router.get("/")
async def index(request: Request, user: OptionalUser, db: DbSession):
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    conns = await list_for_user(db, user.id)
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "request": request,
            "user": user,
            "connections": conns,
            "rdp_available": RdpSession.backend_available(),
        },
    )


@router.get("/users")
async def users_page(request: Request, user: AdminUser, db: DbSession):
    result = await db.execute(
        select(User, func.count(Connection.id))
        .outerjoin(Connection, Connection.owner_id == User.id)
        .group_by(User.id)
        .order_by(User.username.asc())
    )
    users = [
        {
            "id": row_user.id,
            "username": row_user.username,
            "is_admin": row_user.is_admin,
            "is_active": row_user.is_active,
            "connections_count": count,
            "created_at": row_user.created_at,
        }
        for row_user, count in result.all()
    ]
    return templates.TemplateResponse(
        request,
        "users.html",
        {
            "request": request,
            "user": user,
            "users": users,
            "created": request.query_params.get("created") == "1",
            "reset": request.query_params.get("reset") == "1",
            "error": request.query_params.get("error"),
        },
    )


@router.get("/connect/{conn_id}")
async def connect_page(conn_id: int, request: Request, user: OptionalUser, db: DbSession):
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    conn = await find_owned(db, conn_id, user.id)
    if not conn:
        return RedirectResponse(url="/", status_code=303)

    template = {
        "ssh": "terminal.html",
        "rdp": "rdp.html",
        "vnc": "vnc.html",
    }.get(conn.protocol, "terminal.html")

    return templates.TemplateResponse(
        request,
        template,
        {
            "request": request,
            "user": user,
            "conn": conn,
            "rdp_available": RdpSession.backend_available(),
            "rdp_quality_default": DEFAULT_RDP_QUALITY,
            "embed": request.query_params.get("embed") == "1",
        },
    )


@router.get("/workspace")
async def workspace_page(request: Request, user: OptionalUser, db: DbSession):
    if not user:
        return RedirectResponse(url="/login", status_code=303)

    conns = await list_for_user(db, user.id)
    open_id_raw = request.query_params.get("open")
    open_id: int | None = None
    if open_id_raw:
        try:
            open_id = int(open_id_raw)
        except ValueError:
            open_id = None
    return templates.TemplateResponse(
        request,
        "workspace.html",
        {
            "request": request,
            "user": user,
            "connections": conns,
            "open_id": open_id,
        },
    )

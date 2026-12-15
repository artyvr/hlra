from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import User
from app.routers import auth, connections, terminal
from app.security import hash_password

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


async def _bootstrap_admin() -> None:
    async with SessionLocal() as db:
        count = (await db.execute(select(func.count(User.id)))).scalar_one()
        if count == 0:
            admin = User(
                username=settings.admin_username,
                password_hash=hash_password(settings.admin_password),
                is_admin=True,
                is_active=True,
            )
            db.add(admin)
            await db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    await init_db()
    await _bootstrap_admin()
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

app.include_router(auth.router)
app.include_router(connections.router)
app.include_router(terminal.router)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}


@app.get("/login")
async def login_page(request: Request):
    # If no users exist, show setup form.
    async with SessionLocal() as db:
        count = (await db.execute(select(func.count(User.id)))).scalar_one()
    return templates.TemplateResponse(
        request,
        "login.html",
        {"request": request, "setup_mode": count == 0, "error": request.query_params.get("error")},
    )


@app.get("/")
async def index(request: Request):
    # Manual auth check for HTML page.
    from app.security import read_session_token

    token = request.cookies.get(settings.session_cookie_name)
    data = read_session_token(token) if token else None
    if not data or "uid" not in data:
        return RedirectResponse(url="/login", status_code=303)

    async with SessionLocal() as db:
        result = await db.execute(select(User).where(User.id == int(data["uid"])))
        user = result.scalar_one_or_none()
        if not user or not user.is_active:
            return RedirectResponse(url="/login", status_code=303)

        from app.models import Connection

        conns_result = await db.execute(
            select(Connection).where(Connection.owner_id == user.id).order_by(Connection.name.asc())
        )
        conns = conns_result.scalars().all()

    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "request": request,
            "user": user,
            "connections": conns,
            "guacd_configured": bool(settings.guacd_host),
        },
    )


@app.get("/connect/{conn_id}")
async def connect_page(conn_id: int, request: Request):
    from app.models import Connection
    from app.security import read_session_token

    token = request.cookies.get(settings.session_cookie_name)
    data = read_session_token(token) if token else None
    if not data or "uid" not in data:
        return RedirectResponse(url="/login", status_code=303)

    async with SessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.id == int(data["uid"])))
        ).scalar_one_or_none()
        if not user or not user.is_active:
            return RedirectResponse(url="/login", status_code=303)
        conn = (
            await db.execute(
                select(Connection).where(Connection.id == conn_id, Connection.owner_id == user.id)
            )
        ).scalar_one_or_none()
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
            "guacd_configured": bool(settings.guacd_host),
        },
    )

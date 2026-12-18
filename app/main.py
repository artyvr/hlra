from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import User
from app.routers import auth, connections, pages, terminal, users
from app.security import hash_password

BASE_DIR = Path(__file__).resolve().parent.parent


async def _bootstrap_admin() -> None:
    async with SessionLocal() as db:
        count = (await db.execute(select(func.count(User.id)))).scalar_one()
        if count == 0:
            db.add(
                User(
                    username=settings.admin_username,
                    password_hash=hash_password(settings.admin_password),
                    is_admin=True,
                    is_active=True,
                )
            )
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
app.include_router(users.router)
app.include_router(terminal.router)
app.include_router(pages.router)


@app.get("/healthz")
async def healthz():
    return {"status": "ok"}

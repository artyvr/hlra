from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request, status
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import ValidationError
from sqlalchemy import func, select

from app.config import settings
from app.deps import AdminUser, DbSession
from app.http_utils import wants_json
from app.models import Connection, User
from app.schemas import PasswordChange, UserCreate
from app.security import create_session_token, hash_password, password_session_marker
from app.services.connection_service import build_connection, parse_connections_json

router = APIRouter(prefix="/api/users", tags=["users"])


def _user_to_dict(user: User, connections_count: int) -> dict:
    return {
        "id": user.id,
        "username": user.username,
        "is_admin": user.is_admin,
        "is_active": user.is_active,
        "connections_count": connections_count,
    }


@router.get("")
async def list_users(user: AdminUser, db: DbSession):
    result = await db.execute(
        select(User, func.count(Connection.id))
        .outerjoin(Connection, Connection.owner_id == User.id)
        .group_by(User.id)
        .order_by(User.username.asc())
    )
    return {"items": [_user_to_dict(row_user, count) for row_user, count in result.all()]}


@router.post("")
async def create_user(
    request: Request,
    admin: AdminUser,
    db: DbSession,
    username: Annotated[str, Form()],
    password: Annotated[str, Form()],
    connections: Annotated[str, Form()] = "[]",
):
    try:
        payload = UserCreate(username=username.strip(), password=password)
    except ValidationError as exc:
        if wants_json(request):
            raise HTTPException(status_code=400, detail="Invalid user data") from exc
        return RedirectResponse(url="/users?error=invalid", status_code=status.HTTP_303_SEE_OTHER)

    dup = await db.execute(select(User.id).where(User.username == payload.username))
    if dup.scalar_one_or_none() is not None:
        if wants_json(request):
            raise HTTPException(status_code=409, detail="Username already exists")
        return RedirectResponse(url="/users?error=exists", status_code=status.HTTP_303_SEE_OTHER)

    try:
        new_connections = parse_connections_json(connections)
    except HTTPException:
        if wants_json(request):
            raise
        return RedirectResponse(
            url="/users?error=connection", status_code=status.HTTP_303_SEE_OTHER
        )

    new_user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        is_admin=False,
        is_active=True,
    )
    db.add(new_user)
    await db.flush()  # get the id for owned connections

    for item in new_connections:
        db.add(build_connection(new_user.id, item))

    await db.commit()
    await db.refresh(new_user)

    result = await db.execute(
        select(func.count(Connection.id)).where(Connection.owner_id == new_user.id)
    )
    data = _user_to_dict(new_user, int(result.scalar_one()))
    if wants_json(request):
        return data
    return RedirectResponse(url="/users?created=1", status_code=status.HTTP_303_SEE_OTHER)


@router.post("/{target_id}/reset-password")
async def reset_password(
    target_id: int,
    request: Request,
    admin: AdminUser,
    db: DbSession,
    password: Annotated[str, Form()],
):
    try:
        change = PasswordChange(password=password)
    except ValidationError as exc:
        if wants_json(request):
            raise HTTPException(status_code=400, detail="Invalid password") from exc
        return RedirectResponse(url="/users?error=password", status_code=status.HTTP_303_SEE_OTHER)

    result = await db.execute(select(User).where(User.id == target_id))
    target = result.scalar_one_or_none()
    if not target:
        if wants_json(request):
            raise HTTPException(status_code=404, detail="User not found")
        return RedirectResponse(url="/users?error=notfound", status_code=status.HTTP_303_SEE_OTHER)

    target.password_hash = hash_password(change.password)
    await db.commit()

    response = (
        JSONResponse({"ok": True})
        if wants_json(request)
        else RedirectResponse(url="/users?reset=1", status_code=status.HTTP_303_SEE_OTHER)
    )

    # Resetting own password invalidates the current session marker; reissue cookie.
    if target.id == admin.id:
        token = create_session_token(
            {
                "uid": admin.id,
                "u": admin.username,
                "pm": password_session_marker(target.password_hash),
            }
        )
        response.set_cookie(
            settings.session_cookie_name,
            token,
            max_age=settings.session_max_age,
            httponly=True,
            samesite="lax",
            secure=settings.secure_cookies,
            path="/",
        )
    return response

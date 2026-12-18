from __future__ import annotations

from typing import Annotated

from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db import get_db
from app.models import User
from app.security import read_session_token, session_token_matches_password

DbSession = Annotated[AsyncSession, Depends(get_db)]


def _token_from_request(request: Request, session_token: str | None) -> str | None:
    """Session cookie is primary; Bearer tokens remain available for API clients."""
    if session_token:
        return session_token
    authorization = request.headers.get("authorization", "")
    if authorization.lower().startswith("bearer "):
        return authorization.split(" ", 1)[1].strip()
    return None


async def authenticate_user(db: AsyncSession, token: str | None) -> User | None:
    """Single source of truth for session validation, shared by HTML and API paths."""
    if not token:
        return None
    data = read_session_token(token)
    if not data:
        return None
    try:
        user_id = int(data["uid"])
    except (KeyError, TypeError, ValueError):
        return None

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if not user or not user.is_active:
        return None
    if not session_token_matches_password(data, user.password_hash):
        return None
    return user


async def get_current_user(
    request: Request,
    db: DbSession,
    session_token: Annotated[str | None, Cookie(alias=settings.session_cookie_name)] = None,
) -> User:
    token = _token_from_request(request, session_token)
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    user = await authenticate_user(db, token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired session"
        )
    return user


async def get_current_user_optional(
    request: Request,
    db: DbSession,
    session_token: Annotated[str | None, Cookie(alias=settings.session_cookie_name)] = None,
) -> User | None:
    """Soft variant for HTML pages, which redirect to /login when no user is found."""
    return await authenticate_user(db, _token_from_request(request, session_token))


async def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin required")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(get_current_user_optional)]
AdminUser = Annotated[User, Depends(require_admin)]

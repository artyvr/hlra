from __future__ import annotations

from pydantic import BaseModel, Field

from app.models import Protocol


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=4, max_length=256)
    # Privileges are never accepted from a form: new users are always non-admin.


class PasswordChange(BaseModel):
    password: str = Field(min_length=4, max_length=256)


class ConnectionCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    protocol: Protocol
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    username: str = Field(default="", max_length=128)
    password: str = Field(default="", max_length=512)
    notes: str = Field(default="", max_length=4000)

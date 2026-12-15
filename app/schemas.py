from __future__ import annotations

from pydantic import BaseModel, Field

from app.models import Protocol


class LoginForm(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class UserCreate(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=4, max_length=256)
    is_admin: bool = False


class UserOut(BaseModel):
    id: int
    username: str
    is_admin: bool
    is_active: bool

    model_config = {"from_attributes": True}


class ConnectionBase(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    protocol: Protocol
    host: str = Field(min_length=1, max_length=255)
    port: int = Field(ge=1, le=65535)
    username: str = Field(default="", max_length=128)
    password: str = Field(default="", max_length=512)
    notes: str = Field(default="", max_length=4000)


class ConnectionCreate(ConnectionBase):
    pass


class ConnectionUpdate(ConnectionBase):
    pass


class ConnectionOut(BaseModel):
    id: int
    name: str
    protocol: Protocol
    host: str
    port: int
    username: str
    notes: str
    has_password: bool = False

    model_config = {"from_attributes": True}

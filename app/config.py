from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="HLRA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "HLRA"
    secret_key: str = "change-me-to-a-long-random-secret"
    database_url: str = "sqlite+aiosqlite:///./data/hlra.db"
    host: str = "0.0.0.0"
    port: int = 8000

    admin_username: str = "admin"
    admin_password: str = "admin"

    # RDP session backend (FreeRDP + virtual X display + VNC bridge).
    rdp_freerdp_bin: str = "xfreerdp3"
    rdp_vnc_bin: str = "x11vnc"
    rdp_xvfb_bin: str = "Xvfb"
    rdp_display_min: int = 100
    rdp_display_max: int = 199
    rdp_connect_timeout: float = 25.0
    rdp_color_depth: int = Field(default=24, ge=8, le=32)

    secure_cookies: bool = False
    session_cookie_name: str = "hlra_session"
    session_max_age: int = 60 * 60 * 24 * 7  # 7 days

    @field_validator("rdp_display_max")
    @classmethod
    def _validate_display_range(cls, value: int, info) -> int:
        minimum = info.data.get("rdp_display_min", 100)
        if value < minimum:
            raise ValueError("rdp_display_max must be >= rdp_display_min")
        return value

    @property
    def db_path(self) -> Path | None:
        """Return filesystem path for sqlite URLs, if applicable."""
        prefix = "sqlite+aiosqlite:///"
        if self.database_url.startswith(prefix):
            raw = self.database_url[len(prefix) :]
            return Path(raw)
        return None


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()

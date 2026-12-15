from __future__ import annotations

from pathlib import Path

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

    guacd_host: str = ""
    guacd_port: int = 4822

    secure_cookies: bool = False
    session_cookie_name: str = "hlra_session"
    session_max_age: int = 60 * 60 * 24 * 7  # 7 days

    @property
    def db_path(self) -> Path | None:
        """Return filesystem path for sqlite URLs, if applicable."""
        prefix = "sqlite+aiosqlite:///"
        if self.database_url.startswith(prefix):
            raw = self.database_url[len(prefix) :]
            return Path(raw)
        return None


settings = Settings()

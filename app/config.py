from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    watch_gemini_model: str = "gemini-3.5-flash-lite"

    app_password: str = "mesinvideo123"
    session_secret: str = "dev-secret-change-in-production-please"

    root_path: str = "/mesinvideo"
    host: str = "127.0.0.1"
    port: int = 8085
    data_dir: str = str(BASE_DIR / "data")

    @property
    def data_path(self) -> Path:
        p = Path(self.data_dir)
        if not p.is_absolute():
            p = BASE_DIR / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def jobs_path(self) -> Path:
        p = self.data_path / "jobs"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def db_path(self) -> Path:
        return self.data_path / "mesinvideo.db"


settings = Settings()

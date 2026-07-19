from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "sqlite:///data/broadband.db"
    data_dir: Path = Path("data")
    uploads_dir: Path = Path("uploads")
    backups_dir: Path = Path("backups")
    secret_key: str = "change-me-before-deployment"
    password_encryption_key: str = "change-me-before-deployment"
    totp_issuer: str = "Broadband Asset Register"
    session_minutes: int = 480

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")


@lru_cache
def get_settings() -> Settings:
    return Settings()

from functools import lru_cache
from pathlib import Path
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: Literal["development", "production", "test"] = "production"
    database_url: str = "sqlite:///data/broadband.db"
    data_dir: Path = Path("data")
    uploads_dir: Path = Path("uploads")
    backups_dir: Path = Path("backups")
    secret_key: str = "change-me-before-deployment"
    password_encryption_key: str = "change-me-before-deployment"
    totp_issuer: str = "Broadband Asset Register"
    session_minutes: int = 480
    domain: str = "localhost"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    @model_validator(mode="after")
    def validate_runtime_secrets(self) -> "Settings":
        if self.app_env == "test":
            return self

        normalized_secret = self.secret_key.strip().lower()
        if (
            len(self.secret_key) < 32
            or len(set(self.secret_key)) < 8
            or any(marker in normalized_secret for marker in ("change-me", "replace-with"))
        ):
            raise ValueError("secret_key must be a non-placeholder, non-repeating value of at least 32 characters in production")
        try:
            Fernet(self.password_encryption_key.encode("ascii"))
        except (UnicodeEncodeError, ValueError) as error:
            raise ValueError("password_encryption_key must be a valid Fernet key in production") from error
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

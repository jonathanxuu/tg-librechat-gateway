from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    gateway_host: str = Field(default="127.0.0.1", alias="GATEWAY_HOST")
    gateway_port: int = Field(default=8091, alias="GATEWAY_PORT")
    database_url: str = Field(
        default="mongodb://127.0.0.1:27017/librechat_telegram_gateway", alias="DATABASE_URL"
    )
    secret_key: str = Field(default="", alias="SECRET_KEY")
    librechat_request_timeout_seconds: int = Field(
        default=90, alias="LIBRECHAT_REQUEST_TIMEOUT_SECONDS"
    )
    telegram_poll_timeout_seconds: int = Field(
        default=25, alias="TELEGRAM_POLL_TIMEOUT_SECONDS"
    )
    telegram_reply_timeout_seconds: int = Field(
        default=120, alias="TELEGRAM_REPLY_TIMEOUT_SECONDS"
    )
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")

    @property
    def database_path(self) -> Path:
        return Path(".")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

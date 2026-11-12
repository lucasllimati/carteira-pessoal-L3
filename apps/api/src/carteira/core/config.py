"""Configuração da aplicação lida de variáveis de ambiente (.env local)."""

from enum import StrEnum
from functools import lru_cache

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AppEnv(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PROD = "prod"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: AppEnv = AppEnv.LOCAL
    app_log_level: str = "INFO"
    app_timezone: str = "America/Sao_Paulo"

    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "carteira"
    postgres_user: str = "carteira"
    postgres_password: SecretStr = Field(default=SecretStr(""))

    app_master_key: SecretStr = Field(default=SecretStr(""))
    app_session_secret: SecretStr = Field(default=SecretStr(""))


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

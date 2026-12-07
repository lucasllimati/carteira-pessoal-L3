"""Configuração da aplicação lida de variáveis de ambiente (.env local)."""

import base64
import binascii
from enum import StrEnum
from functools import lru_cache
from typing import Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MASTER_KEY_BYTES = 32
MIN_SESSION_SECRET_LENGTH = 32


class AppEnv(StrEnum):
    LOCAL = "local"
    TEST = "test"
    STAGING = "staging"
    PROD = "prod"


PROTECTED_ENVS = frozenset({AppEnv.STAGING, AppEnv.PROD})


def _is_valid_master_key(value: str) -> bool:
    try:
        return len(base64.b64decode(value, validate=True)) == MASTER_KEY_BYTES
    except (binascii.Error, ValueError):
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: AppEnv = AppEnv.LOCAL
    app_log_level: str = "INFO"
    app_timezone: str = "America/Sao_Paulo"

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "carteira"
    postgres_user: str = "carteira"
    postgres_password: SecretStr = Field(default=SecretStr(""))

    app_master_key: SecretStr = Field(default=SecretStr(""))
    app_session_secret: SecretStr = Field(default=SecretStr(""))

    # Cadastro de novas contas (fora de staging/prod). Sem a flag, só a primeira conta
    # pode ser criada; depois, contas novas exigem ALLOW_REGISTRATION=true.
    allow_registration: bool = False

    # Atrás do Cloudflare Tunnel todo pedido chega do próprio computador; com a flag ligada,
    # o limite de tentativas usa o `CF-Connecting-IP`, mas só se a conexão for do loopback
    # (quem chega de fora nunca escolhe o próprio IP). Deixe desligada sem o túnel.
    trust_cloudflare_ip: bool = False

    # Comparação com o CDI: busca a série pública do Banco Central (só o código da
    # série e o intervalo de datas; nenhum dado da pessoa). Desligue para não sair
    # nenhuma requisição (ADR 0005).
    benchmarks_enabled: bool = True

    # Backup (`python -m carteira.admin backup`): pasta de destino e a chave **pública**
    # age (age1...) para cifrar. A chave privada nunca fica nesta máquina.
    backup_dir: str = ""
    backup_age_recipient: str = ""

    # Limpeza periódica (minutos) de sessões, desafios do 2FA e links de redefinição
    # vencidos, feita pela própria API. 0 desliga (fica só o `admin cleanup` à mão); no
    # máximo 7 dias.
    auth_cleanup_interval_minutes: int = Field(default=60, ge=0, le=7 * 24 * 60)

    @property
    def is_protected_env(self) -> bool:
        """Ambientes com dados reais: exigem segredos fortes e escondem /docs."""
        return self.app_env in PROTECTED_ENVS

    @model_validator(mode="after")
    def _require_strong_secrets_in_protected_envs(self) -> Self:
        if not self.is_protected_env:
            return self
        problems: list[str] = []
        if not _is_valid_master_key(self.app_master_key.get_secret_value()):
            problems.append(f"APP_MASTER_KEY must be base64 of {MASTER_KEY_BYTES} bytes")
        if len(self.app_session_secret.get_secret_value()) < MIN_SESSION_SECRET_LENGTH:
            problems.append(
                f"APP_SESSION_SECRET must have at least {MIN_SESSION_SECRET_LENGTH} characters"
            )
        if not self.postgres_password.get_secret_value():
            problems.append("POSTGRES_PASSWORD must not be empty")
        if problems:
            raise ValueError(f"insecure configuration for {self.app_env}: {'; '.join(problems)}")
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

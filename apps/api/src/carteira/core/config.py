"""Configuração da aplicação lida de variáveis de ambiente (.env local)."""

import base64
import binascii
from enum import StrEnum
from functools import lru_cache
from typing import Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from carteira.core.crypto import Keys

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
    # Erro de validação nunca repete a entrada: ela tem as chaves e a senha do banco.
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True
    )

    app_env: AppEnv = AppEnv.LOCAL
    app_log_level: str = "INFO"
    # Arquivo de registro com rotação (R13). Vazio, os registros só saem no terminal.
    app_log_file: str = ""
    app_timezone: str = "America/Sao_Paulo"

    postgres_host: str = "127.0.0.1"
    postgres_port: int = 5432
    postgres_db: str = "carteira"
    postgres_user: str = "carteira"
    postgres_password: SecretStr = Field(default=SecretStr(""))

    # Papel de execução (R5): só lê e grava linhas, sem criar nem apagar tabelas. Vazio, a API
    # usa o dono do banco. Crie com `python -m carteira.admin db-role` (production.md).
    postgres_app_user: str = ""
    postgres_app_password: SecretStr = Field(default=SecretStr(""))

    app_master_key: SecretStr = Field(default=SecretStr(""))
    app_session_secret: SecretStr = Field(default=SecretStr(""))
    # Chave dos HMACs (deduplicação de Finanças, número da conta, códigos de recuperação e
    # assinatura dos backups). Vazia = a própria APP_MASTER_KEY (como sempre foi). Antes de
    # trocar a chave mestra, ponha aqui o valor atual dela: o HMAC não pode ser refeito sem
    # o valor original, então esta chave fica fixa (runbook key-rotation.md).
    app_hash_key: SecretStr = Field(default=SecretStr(""))

    # Cadastro de novas contas (fora de staging/prod). Sem a flag, só a primeira conta
    # pode ser criada; depois, contas novas exigem ALLOW_REGISTRATION=true.
    allow_registration: bool = False

    # Exige a verificação em duas etapas antes de abrir qualquer dado. Sem valor, vale para
    # staging e prod; no uso local fica a critério da pessoa.
    require_two_factor: bool | None = None

    # Atrás do Cloudflare Tunnel todo pedido chega do próprio computador; com a flag ligada,
    # o limite de tentativas usa o `CF-Connecting-IP`, mas só se a conexão for do loopback
    # (quem chega de fora nunca escolhe o próprio IP). Deixe desligada sem o túnel.
    trust_cloudflare_ip: bool = False
    # O mesmo atrás do Tailscale Funnel, que escreve o IP real no `X-Forwarded-For` por cima
    # do que o visitante mandar. Só um dos dois: sem o túnel certo, o header seria forjável.
    trust_tailscale_ip: bool = False

    # Comparação com o CDI: busca a série pública do Banco Central (só o código da
    # série e o intervalo de datas; nenhum dado da pessoa). Desligue para não sair
    # nenhuma requisição (ADR 0005).
    benchmarks_enabled: bool = True

    # Dia do pagamento dos proventos dos EUA (Massive, ADR 0025): chave gratuita e pessoal.
    # Vazia, nada é perguntado e o provento estimado fica na data-ex.
    massive_api_key: SecretStr = Field(default=SecretStr(""))

    # Backup (`python -m carteira.admin backup`): pasta de destino e a chave **pública**
    # age (age1...) para cifrar. A chave privada nunca fica nesta máquina.
    backup_dir: str = ""
    backup_age_recipient: str = ""
    # Segunda cópia (opcional, desligada se vazia): pasta fora do repositório, de
    # preferência em outro disco. Recebe o mesmo arquivo já cifrado e a mesma retenção.
    backup_copy_dir: str = ""

    # Limpeza periódica (minutos) de sessões, desafios do 2FA e links de redefinição
    # vencidos, feita pela própria API. 0 desliga (fica só o `admin cleanup` à mão); no
    # máximo 7 dias.
    auth_cleanup_interval_minutes: int = Field(default=60, ge=0, le=7 * 24 * 60)

    # Retenção da auditoria (`audit_events`), em dias: a mesma limpeza periódica apaga o
    # que passou disso. Decisão do dono (D3): 2 anos. Mínimo de 30 dias (os limites do 2FA
    # contam eventos recentes).
    audit_retention_days: int = Field(default=730, ge=30, le=36500)

    # Passkeys (WebAuthn, ADR 0022). O RP ID é o domínio da web (sem esquema nem porta) e
    # as origens são as URLs exatas de onde a tela da web abre, separadas por vírgula. A
    # passkey fica presa a esse domínio: trocar o RP ID invalida as cadastradas.
    webauthn_rp_id: str = "localhost"
    webauthn_rp_name: str = "Carteira Pessoal"
    webauthn_origins: str = "http://localhost:3000"

    @field_validator("massive_api_key")
    @classmethod
    def _clean_massive_key(cls, key: SecretStr) -> SecretStr:
        """Vai num cabeçalho HTTP: sem espaços nas pontas e só ASCII visível."""
        text = key.get_secret_value().strip()
        if not all("!" <= char <= "~" for char in text):
            raise ValueError("MASSIVE_API_KEY has invalid characters")
        return SecretStr(text)

    @property
    def webauthn_origin_list(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.webauthn_origins.split(",") if o.strip()]

    @property
    def hash_key(self) -> str:
        """Chave dos HMACs: `APP_HASH_KEY` ou, sem ela, a `APP_MASTER_KEY`."""
        return self.app_hash_key.get_secret_value() or self.app_master_key.get_secret_value()

    @property
    def keys(self) -> Keys:
        return Keys(master=self.app_master_key.get_secret_value(), hashing=self.hash_key)

    @property
    def is_protected_env(self) -> bool:
        """Ambientes com dados reais: exigem segredos fortes e escondem /docs."""
        return self.app_env in PROTECTED_ENVS

    @property
    def two_factor_required(self) -> bool:
        if self.require_two_factor is None:
            return self.is_protected_env
        return self.require_two_factor

    @model_validator(mode="after")
    def _valid_app_role(self) -> Self:
        user = self.postgres_app_user
        if bool(user) != bool(self.postgres_app_password.get_secret_value()):
            raise ValueError("POSTGRES_APP_USER and POSTGRES_APP_PASSWORD go together")
        if user and user == self.postgres_user:
            raise ValueError("POSTGRES_APP_USER must differ from POSTGRES_USER")
        return self

    @model_validator(mode="after")
    def _valid_hash_key(self) -> Self:
        key = self.app_hash_key.get_secret_value()
        if key and not _is_valid_master_key(key):
            raise ValueError(f"APP_HASH_KEY must be base64 of {MASTER_KEY_BYTES} bytes")
        return self

    @model_validator(mode="after")
    def _valid_webauthn(self) -> Self:
        """Cada origem tem de estar no domínio do RP ID e, fora de localhost, ser https."""
        rp_id = self.webauthn_rp_id.strip().lower()
        origins = self.webauthn_origin_list
        bare = rp_id and "/" not in rp_id and ":" not in rp_id
        # Um domínio de verdade (com ponto), nunca um sufixo como "com"; ou localhost.
        if not bare or (rp_id != "localhost" and "." not in rp_id) or not origins:
            raise ValueError("WEBAUTHN_RP_ID must be a bare host and WEBAUTHN_ORIGINS non-empty")
        for origin in origins:
            parsed = urlsplit(origin)
            host = (parsed.hostname or "").lower()
            if parsed.scheme not in {"http", "https"} or parsed.path or parsed.query:
                raise ValueError(f"WEBAUTHN_ORIGINS has an invalid origin: {origin}")
            if host != rp_id and not host.endswith(f".{rp_id}"):
                raise ValueError(f"WEBAUTHN_ORIGINS {origin} is outside WEBAUTHN_RP_ID")
            # O navegador só aceita http em localhost; fora dele, a origem é https.
            if rp_id != "localhost" and parsed.scheme != "https":
                raise ValueError(f"WEBAUTHN_ORIGINS must use https in {self.app_env}")
        return self

    @model_validator(mode="after")
    def _one_tunnel_at_a_time(self) -> Self:
        if self.trust_cloudflare_ip and self.trust_tailscale_ip:
            raise ValueError("set only one of TRUST_CLOUDFLARE_IP and TRUST_TAILSCALE_IP")
        return self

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

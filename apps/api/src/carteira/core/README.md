# carteira.core: infraestrutura transversal

| Arquivo | Para que serve |
|---|---|
| `config.py` | `Settings` (pydantic-settings) lê as variáveis do ambiente/`.env`: ambiente (`AppEnv`), log, fuso, PostgreSQL, chave mestra e segredo de sessão (como `SecretStr`, nunca impressos). `get_settings()` devolve uma instância única em cache. |
| `logging.py` | Logging da aplicação com **redação de PII**: `redact()` troca CPF, CNPJ e números longos (conta/cartão) por marcadores; `PiiRedactingFilter` aplica isso a toda mensagem; `configure_logging()` instala o handler na raiz. |

## Regras

- Segredos só via ambiente; nunca default real no código.
- A redação de PII é **rede de segurança**: o código não deve logar PII de propósito (ver `.claude/rules/python.md`).
- Próximos módulos: `crypto.py` (AES-256-GCM com envelope por usuário), `security.py` (Argon2id, TOTP, sessão).

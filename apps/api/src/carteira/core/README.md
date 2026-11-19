# carteira.core: infraestrutura transversal

| Arquivo | Para que serve |
|---|---|
| `config.py` | `Settings` (pydantic-settings) lê as variáveis do ambiente/`.env`: ambiente (`AppEnv`), log, fuso, PostgreSQL, chave mestra e segredo de sessão (como `SecretStr`, nunca impressos). `get_settings()` devolve uma instância única em cache. |
| `security.py` | Senhas e sessões: `validate_password` (mínimo de 12 caracteres, recusa senhas óbvias), `hash_password`/`verify_password` (Argon2id, no máximo 4 simultâneos; acima disso `HashingBusyError` → 503, para não estourar memória), `new_session_token` (256 bits) e `hash_token` (SHA-256; só isso vai ao banco). |
| `logging.py` | Logging com **redação de PII**: `redact()` troca CPF, CNPJ e números de 12 a 19 dígitos (conta/cartão) por marcadores; `RedactingFormatter` aplica a redação ao registro **já formatado** (mensagem, argumentos, traceback e stack); `configure_logging()` instala o handler na raiz e nos loggers do uvicorn. |

## config.py em detalhe

- `AppEnv`: `local`, `test`, `staging`, `prod`. `PROTECTED_ENVS` = staging e prod (ambientes com dados reais).
- `Settings.is_protected_env`: usado para esconder `/docs` e para exigir segredos fortes.
- **Fail-fast:** em staging/prod a aplicação não sobe (erro de validação na inicialização) se:
  - `APP_MASTER_KEY` não for base64 de exatamente 32 bytes (chave AES-256);
  - `APP_SESSION_SECRET` tiver menos de 32 caracteres;
  - `POSTGRES_PASSWORD` estiver vazio.
- Em `local`/`test` os segredos podem ficar vazios para facilitar o desenvolvimento.
- `benchmarks_enabled` (`BENCHMARKS_ENABLED`, padrão `true`): busca o CDI público do Banco Central para comparar o rendimento (só código da série e datas; ADR 0005). Com `false`, nenhuma requisição sai e a comparação usa só o que já está guardado.
- `allow_registration` (`ALLOW_REGISTRATION`, padrão `false`): sem ela, só a primeira conta pode ser criada no local; fora do local o cadastro é sempre fechado.

## logging.py em detalhe

- A redação acontece no `format()` do formatter, então cobre também tracebacks de exceções (um filtro sobre `record.msg` deixaria passar).
- Os loggers `uvicorn`, `uvicorn.error` e `uvicorn.access` têm handlers próprios e não propagam; `configure_logging()` os aponta para o mesmo handler com redação.
- Limitação conhecida: números de conta com menos de 12 dígitos não são mascarados (mascarar todo número curto apagaria valores e datas). A defesa principal continua sendo **não logar PII** (`.claude/rules/python.md`).
- `configure_logging(level, stream)` aceita um stream para testes.

## Próximos módulos

`crypto.py` (AES-256-GCM com envelope por usuário) e `security.py` (Argon2id, TOTP, sessão).

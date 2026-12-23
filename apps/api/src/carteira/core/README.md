# carteira.core: infraestrutura transversal

| Arquivo | Para que serve |
| --- | --- |
| `config.py` | `Settings` (pydantic-settings) lê as variáveis do ambiente/`.env`: ambiente (`AppEnv`), log, fuso, PostgreSQL, chave mestra e segredo de sessão (como `SecretStr`, nunca impressos). `get_settings()` devolve uma instância única em cache. Backup: `BACKUP_DIR` (pasta) e `BACKUP_AGE_RECIPIENT` (chave pública age). `APP_HASH_KEY` (opcional, validada): chave dos HMACs, vazia = a mestra; `hash_key` e `keys` (`Keys` com as duas). `BACKUP_COPY_DIR` (segunda cópia, vazia = desligada) e `AUDIT_RETENTION_DAYS` (padrão 730, mínimo 30). `hide_input_in_errors`: erro de validação nunca repete as chaves. |
| `security.py` | Senhas e sessões: `validate_password` (mínimo de 12 caracteres, recusa senhas óbvias e as 10 mil mais comuns, da lista offline `common_passwords.txt`, mesmo com números, símbolos e espaços no meio), `hash_password`/`verify_password` (Argon2id, no máximo 4 simultâneos; acima disso `HashingBusyError` → 503, para não estourar memória), `new_session_token` (256 bits) e `hash_token` (SHA-256; só isso vai ao banco). |
| `common_passwords.txt` | Dado do `validate_password`: as 10 mil senhas mais usadas, em minúsculas e sem símbolos nem espaço (as de menos de 3 letras e as só de dígitos saem). Fonte: SecLists, `Passwords/Common-Credentials/10k-most-common.txt`, licença MIT (https://github.com/danielmiessler/SecLists). Nada sai do computador para conferir a senha. |
| `crypto.py` | Cifra campo a campo (AES-256-GCM, só `cryptography`): `new_wrapped_data_key(chave mestra, owner=...)` cria a chave de dados (DEK) de uma pessoa já embrulhada pela chave mestra (`APP_MASTER_KEY`), com a pessoa no contexto do embrulho; `FieldCipher.for_user(chave mestra, DEK embrulhada, owner=...)` cifra e decifra com nonce aleatório e um contexto (AAD) que amarra o valor à coluna e à pessoa. Formato: versão + nonce + texto cifrado com a tag. Qualquer adulteração, troca de contexto, DEK copiada de outra pessoa, outra DEK ou outra chave mestra levanta `DecryptionError`. `master_key_ready` diz se a chave mestra é base64 válido de 32 bytes (a API responde 503 explicando quando não é). `keyed_hash` (HMAC-SHA256 com chave derivada da mestra por HKDF, por finalidade) guarda segredos curtos que só precisam ser comparados, como os códigos de recuperação. `keyed_mac`/`keyed_mac_matches`: HMAC-SHA256 de bytes com chave derivada por finalidade (o backup usa `backup-auth`), conferido em tempo constante. `Keys` (mestra para embrulhar as DEKs e chave dos HMACs, fora do `repr`): a mestra pode ser trocada; a dos HMACs fica fixa (HMAC não se refaz sem o valor original). `encrypt_bytes`/`decrypt_bytes`: o mesmo envelope para conteúdo binário (comprovantes); a troca da chave mestra usa essas para toda coluna. |
| `backup.py` | Regras do backup sem I/O: nome `carteira-<instante UTC>.dump.age` e leitura de volta (`stamp_of`, `None` para nome fora do padrão ou data inexistente), retenção `retained` (o mais recente de cada um dos últimos 7 dias, 4 semanas ISO e 12 meses, no fuso de São Paulo; datas no futuro ficam e não ocupam vaga), cifra **age** (X25519, `pyrage`) para uma chave **pública** (`new_key_pair`, `encrypt`, `decrypt`) e a autenticação: `seal` põe cabeçalho e HMAC do dump (chave derivada da `APP_MASTER_KEY`) dentro do arquivo cifrado e `unseal` recusa backup sem HMAC válido. `BackupError`. `seal`/`unseal` recebem `auth_key` (a chave dos HMACs), então backups de antes de uma troca da chave mestra continuam aceitos. |
| `plural.py` | `pick(n, singular, plural)` e `count(n, singular, plural=None)`: o plural em português dos textos que a pessoa lê (auditoria, notas da importação). 1 fica no singular; zero e o resto no plural; nunca "lançamento(s)". Mesma regra de `apps/web/src/lib/plural.ts`. |
| `totp.py` | TOTP (RFC 6238) pelo `cryptography`: `new_secret` (160 bits em base32), `provisioning_uri` (`otpauth://`, emissor Carteira, rótulo sem o e-mail inteiro) e `verify_code(segredo, código, agora, last_step=...)`: 6 dígitos, passo de 30 s, aceita o vizinho de cada lado e nunca um passo igual ou anterior ao último usado (sem reuso). Devolve o passo aceito. |
| `logging.py` | Logging com **redação de PII**: `redact()` troca CPF, CNPJ e números de 12 a 19 dígitos (conta/cartão) por marcadores; `RedactingFormatter` aplica a redação ao registro **já formatado** (mensagem, argumentos, traceback e stack); `configure_logging()` instala o handler na raiz e nos loggers do uvicorn; `DropQueryFilter` tira a consulta (`?...`) das URLs do log de acesso. |

## config.py em detalhe

- `AppEnv`: `local`, `test`, `staging`, `prod`. `PROTECTED_ENVS` = staging e prod (ambientes com dados reais).
- `Settings.is_protected_env`: usado para esconder `/docs` e para exigir segredos fortes.
- **Fail-fast:** em staging/prod a aplicação não sobe (erro de validação na inicialização) se:
  - `APP_MASTER_KEY` não for base64 de exatamente 32 bytes (chave AES-256);
  - `APP_SESSION_SECRET` tiver menos de 32 caracteres;
  - `POSTGRES_PASSWORD` estiver vazio.
- Em `local`/`test` os segredos podem ficar vazios para facilitar o desenvolvimento.
- `benchmarks_enabled` (`BENCHMARKS_ENABLED`, padrão `true`): busca o CDI público do Banco Central para comparar o rendimento (só código da série e datas; ADR 0005). Com `false`, nenhuma requisição sai e a comparação usa só o que já está guardado.
- `allow_registration` (`ALLOW_REGISTRATION`, padrão `false`): sem ela, só a primeira conta pode ser criada no local; fora do local o cadastro é sempre fechado (só entra quem tem convite: `python -m carteira.admin invite`).
- `trust_cloudflare_ip` (`TRUST_CLOUDFLARE_IP`, padrão `false`): atrás do Cloudflare Tunnel, o limite de tentativas **e o de alterações por minuto** usam o `CF-Connecting-IP` (sem isso, todos os visitantes dividiriam o balde do túnel), mas só se a conexão vier do loopback e o valor for um IP válido. Sem o túnel, deixe desligada.
- Passkeys (ADR 0022): `webauthn_rp_id` (`WEBAUTHN_RP_ID`, padrão `localhost`; o domínio da web, sem esquema nem porta), `webauthn_rp_name` (`WEBAUTHN_RP_NAME`) e `webauthn_origins` (`WEBAUTHN_ORIGINS`, padrão `http://localhost:3000`; URLs exatas separadas por vírgula). A validação recusa origem fora do domínio do RP ID, origem com caminho, `http` fora de `localhost` e RP ID sem ponto (sufixo público). Trocar o RP ID invalida as passkeys cadastradas.

## logging.py em detalhe

- A redação acontece no `format()` do formatter, então cobre também tracebacks de exceções (um filtro sobre `record.msg` deixaria passar).
- Os loggers `uvicorn`, `uvicorn.error` e `uvicorn.access` têm handlers próprios e não propagam; `configure_logging()` os aponta para o mesmo handler com redação.
- Limitação conhecida: números de conta com menos de 12 dígitos não são mascarados (mascarar todo número curto apagaria valores e datas). A defesa principal continua sendo **não logar PII** (`.claude/rules/python.md`).
- `configure_logging(level, stream)` aceita um stream para testes.

## Próximos módulos

Rotação da chave mestra (reembrulhar as DEKs) e cifra dos próximos campos sensíveis (tokens de conectores) com o mesmo `crypto.py`.

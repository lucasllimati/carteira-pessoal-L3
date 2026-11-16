# carteira.application: casos de uso

Orquestra o domínio com as portas de I/O. Cada caso de uso é uma operação que o usuário (ou um job) dispara.

| Arquivo | Para que serve |
|---|---|
| `account.py` | LGPD: `export_data` (tudo do usuário em JSON, valores como string decimal, sessão atual marcada; sem segredos nem chaves internas), `revoke_other_sessions` (exige a senha atual; limpa as expiradas e mantém só a sessão do cookie atual) e `delete_account` (exige a palavra `APAGAR` e a senha atual; trava o usuário como a importação e apaga a conta, e o cascade leva sessões, importações e lançamentos). `verify_current_password` é a reautenticação comum. |
| `auth.py` | Cadastro, login e sessão: e-mail normalizado e validado, senha pela política de `core/security.py`, hash Argon2id, sessão de 30 dias (só o hash do token vai ao banco), mensagem única de credencial inválida e tempo constante quando o e-mail não existe. |
| `imports.py` | Ledger salvo: `import_file` (trava o usuário durante a importação; valores acima dos limites das colunas → erro de domínio; nome de arquivo sem caracteres de controle; arquivo repetido não muda nada; `dedupe_key` por lançamento; revalida o ledger inteiro e desfaz tudo se ficar inconsistente), `delete_import`, `load_portfolio` e `dedupe_keys`. |
| `portfolio_preview.py` | `parse_file` escolhe o leitor; `preview_portfolio(nome, bytes)` detecta o formato (Excel pelos bytes iniciais `PK`, CSV pela extensão), lê com o conector certo e calcula a carteira com `build_portfolio`, sem gravar nada. Formato desconhecido → `UnsupportedFileTypeError`. |

Planejados:

| Caso de uso | O que faz |
|---|---|
| `imports` | Recebe arquivo/conector → parse → pré-visualização → grava no ledger (idempotente) → dispara recálculo |
| `recompute` | Recalcula posições, preço médio e proventos elegíveis a partir de uma data |
| `jobs` | Tarefas agendadas: cotações, proventos anunciados, índices (CDI/IPCA), PTAX |

Regras: `.claude/rules/pipelines.md`.

# carteira.application: casos de uso

Orquestra o domínio com as portas de I/O. Cada caso de uso é uma operação que o usuário (ou um job) dispara.

| Arquivo | Para que serve |
|---|---|
| `account.py` | LGPD: `export_data` (tudo do usuário em JSON, valores como string decimal, sessão atual marcada; sem segredos nem chaves internas), `revoke_other_sessions` (exige a senha atual; limpa as expiradas e mantém só a sessão do cookie atual) e `delete_account` (exige a palavra `APAGAR` e a senha atual; trava o usuário como a importação e apaga a conta, e o cascade leva sessões, importações, lançamentos, proventos, classes, metas e auditoria). A exportação v2 inclui proventos, classes, metas e toda a atividade. `verify_current_password` é a reautenticação comum. |
| `auth.py` | Cadastro, login e sessão: e-mail normalizado e validado, senha pela política de `core/security.py`, hash Argon2id, sessão de 30 dias (só o hash do token vai ao banco), mensagem única de credencial inválida e tempo constante quando o e-mail não existe. |
| `dedupe.py` | Chaves de deduplicação: SHA-256 dos campos naturais + ordem de ocorrência (`trade_fields`, `income_fields`, `keys_in_order`). Para lançamentos e proventos manuais, `first_free_key` usa a primeira ocorrência livre, então importar depois o mesmo negócio não duplica. A fórmula das negociações não muda (chaves já gravadas continuam valendo). |
| `trades.py` | Extrato (`list_trades`, mais recente primeiro, com o arquivo de origem) e lançamentos manuais: `create_trade`, `update_trade` (substitui; o id muda) e `delete_trade`. Só os manuais são editáveis; toda mudança trava o usuário, revalida o ledger inteiro (venda maior que a posição ou exclusão de compra que uma venda usa → erro, nada é gravado) e vai para a auditoria. |
| `income.py` | Proventos persistidos: `list_income`, `income_overview(proventos, custo por ativo, hoje)` (indicadores por moeda, série mensal do primeiro provento até hoje, ou até o último provento quando há pagamento futuro anunciado, sem buracos e ranking por ativo com yield on cost dos últimos 12 meses), `create_income` (chave livre, sob trava do usuário) e `delete_income` (só manuais; importados saem desfazendo a importação). Auditados. |
| `allocation.py` | Classes e metas: `resolve_classes` (escolha da pessoa, se combinar com a moeda, senão a sugestão), `class_breakdown` (valor, custo, % e meta por classe e moeda, incluindo classes com meta e sem posição), `contribution_plan` (plano de aporte com a % depois do aporte), `set_asset_class`/`reset_asset_class` (404 se o ativo nunca foi negociado; classe tem que combinar com a moeda) e `set_targets` (metas da moeda somando 100%; vazio apaga; trava o usuário, então dois envios ao mesmo tempo não colidem). Auditados. |
| `history.py` | `load_history(repo, usuário, hoje)`: aportes e valor aplicado mês a mês até o mês de hoje. |
| `imports.py` | Ledger salvo: `import_file` (negociações ou, com o Excel de Movimentação da B3, proventos, sem mexer nas posições; resultado com `kind`; trava o usuário durante a importação; valores acima dos limites das colunas → erro de domínio; nome de arquivo sem caracteres de controle; arquivo repetido não muda nada; `dedupe_key` por lançamento; revalida o ledger inteiro e desfaz tudo se ficar inconsistente), limites por conta (`MAX_TRADES_PER_USER` e `MAX_INCOME_PER_USER`, 50 mil cada, via `require_room`), casas decimais checadas antes do banco (quantidade 10, preço 8, custos e proventos 2), `delete_import` (os proventos da importação saem juntos), `load_portfolio`, `dedupe_keys` e `income_dedupe_keys`. Importar e desfazer vão para a auditoria (nome do arquivo e contagem). |
| `portfolio_preview.py` | `parse_file` escolhe o leitor; `preview_portfolio(nome, bytes)` detecta o formato (Excel pelos bytes iniciais `PK`, CSV pela extensão), lê com o conector certo e calcula a carteira com `build_portfolio`, sem gravar nada. Formato desconhecido → `UnsupportedFileTypeError`. |

Planejados:

| Caso de uso | O que faz |
|---|---|
| `imports` | Recebe arquivo/conector → parse → pré-visualização → grava no ledger (idempotente) → dispara recálculo |
| `recompute` | Recalcula posições, preço médio e proventos elegíveis a partir de uma data |
| `jobs` | Tarefas agendadas: cotações, proventos anunciados, índices (CDI/IPCA), PTAX |

Regras: `.claude/rules/pipelines.md`.

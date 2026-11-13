# carteira.application: casos de uso

Orquestra o domínio com as portas de I/O. Cada caso de uso é uma operação que o usuário (ou um job) dispara.

| Arquivo | Para que serve |
|---|---|
| `portfolio_preview.py` | `preview_portfolio(nome, bytes)`: detecta o formato (Excel pelos bytes iniciais `PK`, CSV pela extensão), lê com o conector certo e calcula a carteira com `build_portfolio`, sem gravar nada. Formato desconhecido → `UnsupportedFileTypeError`. |

Planejados:

| Caso de uso | O que faz |
|---|---|
| `imports` | Recebe arquivo/conector → parse → pré-visualização → grava no ledger (idempotente) → dispara recálculo |
| `recompute` | Recalcula posições, preço médio e proventos elegíveis a partir de uma data |
| `jobs` | Tarefas agendadas: cotações, proventos anunciados, índices (CDI/IPCA), PTAX |

Regras: `.claude/rules/pipelines.md`.

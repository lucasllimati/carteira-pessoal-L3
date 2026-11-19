# docs/runbooks: procedimentos operacionais

| Arquivo | Procedimento |
|---|---|
| `backup-restore.md` | Backup diário cifrado com `age`, teste mensal de restore e rotação da chave mestra (envelope encryption). Esqueleto até o deploy da Fase 1. |
| `price-cache.md` | Apagar e rebuscar os fechamentos públicos de um ativo no cache global (`price_history` e `price_coverage`) quando estiverem errados. |

Cada runbook segue o formato: quando usar, pré-requisitos, passos numerados e como verificar.

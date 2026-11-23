# docs/runbooks: procedimentos operacionais

| Arquivo | Procedimento |
|---|---|
| `backup-restore.md` | Backup diário cifrado com `age`, teste mensal de restore e rotação da chave mestra (envelope encryption). Esqueleto até o deploy da Fase 1. |
| `password-reset.md` | Redefinir a senha de alguém sem e-mail: gerar o link de uso único (30 min), entregar por canal de confiança e o que fazer se der errado (ADR 0010). |
| `price-cache.md` | Apagar e rebuscar os fechamentos públicos de um ativo no cache global (`price_history` e `price_coverage`) quando estiverem errados. |

Cada runbook segue o formato: quando usar, pré-requisitos, passos numerados e como verificar.

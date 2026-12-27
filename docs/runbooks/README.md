# docs/runbooks: procedimentos operacionais

| Arquivo | Procedimento |
| --- | --- |
| `backup-restore.md` | Backup diário cifrado (age, chave pública no `.env`, privada fora da máquina), retenção 7/4/12, agendamento no Windows (`schtasks`), teste mensal de restauração (`backup-check`), restauração de verdade (`backup-restore`, só num banco vazio) e as duas chaves que precisam de cópia (a privada dos backups e a `APP_MASTER_KEY`). Segunda cópia opcional em `BACKUP_COPY_DIR` (D4). |
| `key-rotation.md` | Troca da chave mestra (`APP_MASTER_KEY`) passo a passo: `APP_HASH_KEY`, backup antes, `rotate-master-key`, trocar o `.env`, conferir e guardar a antiga até o próximo backup. |
| `password-reset.md` | Redefinir a senha de alguém sem e-mail: gerar o link de uso único (30 min), entregar por canal de confiança e o que fazer se der errado (ADR 0010). |
| `price-cache.md` | Aquecer o cache com `warm-prices` (só os códigos digitados) e apagar e rebuscar os fechamentos públicos de um ativo no cache global (`price_history` e `price_coverage`) quando estiverem errados. |
| `family-invite.md` | Convidar alguém da família: gerar o convite de cadastro de uso único (7 dias), entregar por canal de confiança, listar e revogar (`invite-list`, `invite-revoke`) e a limpeza automática dos vencidos. |
| `production.md` | Modo de produção neste computador (`pnpm start:prod`), ligar junto com o Windows e abrir para a família pelo Tailscale Funnel (grátis) ou, com domínio próprio, pelo Cloudflare Tunnel: o que conferir antes, os passos, os testes e como fechar. |
| `phone-test.md` | Teste do app no celular em 12 passos (instalar, verificação em duas etapas, chave de acesso, ocultar valores, importar, avisos), com o resultado esperado de cada um. |

Cada runbook segue o formato: quando usar, pré-requisitos, passos numerados e como verificar.

# carteira: pacote principal da API

| Item | Camada | Responsabilidade |
|---|---|---|
| `domain` | Domínio | Regras puras: dinheiro, ativos, lançamentos, posição, preço médio, proventos, IR. Sem I/O. |
| `application` | Casos de uso | Orquestra o domínio e as portas: importar arquivo, recalcular posições, apurar IR. |
| `adapters` | Adaptadores | Implementações de I/O: banco (persistence), conectores de importação, provedores de mercado. |
| `api` | Entrada HTTP | FastAPI: criação do app, rotas, schemas, autenticação. |
| `core` | Transversal | Configuração, logging com redação de PII, (em breve) criptografia e segurança. |
| `admin.py` | Comandos de quem administra o servidor, rodados na própria máquina (nunca pela web): `python -m carteira.admin reset-link <e-mail> --base-url <endereço>` gera o link de redefinição de senha de uso único (30 min), com o token depois do `#` e registro na auditoria (ADR 0010, runbook `password-reset.md`). Backup: `backup-keygen` (par de chaves age; a privada vai para um arquivo novo, para guardar fora da máquina), `backup` (dump cifrado em `BACKUP_DIR` com retenção 7/4/12), `backup-check` (restaura num banco temporário, conta as linhas e confere a migração) e `backup-decrypt` (dump sem cifra num arquivo novo, para restaurar à mão). Runbook `backup-restore.md`. |
| `__init__.py` | — | Define `__version__`, exibida no `/health`. |
| `py.typed` | — | Marca o pacote como tipado (PEP 561) para o mypy. |

## Regra de dependência

- `domain` → não importa nenhum outro pacote do projeto nem framework.
- `application` → importa `domain` e as **portas** (Protocols) definidas no domínio.
- `adapters` → implementam as portas; podem importar `domain` e `core`.
- `api` → importa `application`, `core` e schemas; nunca acessa o banco diretamente.
- `core` → não importa `api`, `application` nem `adapters`.

Cada subpasta tem o próprio README com o detalhe dos arquivos.

# carteira: pacote principal da API

| Item | Camada | Responsabilidade |
| --- | --- | --- |
| `domain` | Domínio | Regras puras: dinheiro, ativos, lançamentos, posição, preço médio, proventos, IR. Sem I/O. |
| `application` | Casos de uso | Orquestra o domínio e as portas: importar arquivos, revalidar o ledger, apurar IR, Finanças, família, limpeza periódica. |
| `adapters` | Adaptadores | Implementações de I/O: banco (persistence), conectores de importação, provedores de mercado. |
| `api` | Entrada HTTP | FastAPI: criação do app, rotas, schemas, autenticação. |
| `core` | Transversal | Configuração, logging com redação de PII, criptografia (AES-256-GCM com chave por pessoa, HMAC), senhas, TOTP e backup. |
| `admin.py` | Comandos de quem administra o servidor, rodados na própria máquina. `grant-admin` e `revoke-admin <e-mail>`: dá ou retira o acesso à tela Administração (ADR 0033). `invite --base-url <endereço>`: convite de cadastro de uso único (7 dias, vale onde o cadastro está fechado); `invite-list` mostra a situação de cada um e `invite-revoke <código>` cancela um pendente. `warm-prices <códigos> [--currency BRL|USD]` aquece o cache público de cotações com a série inteira só dos códigos digitados (não lê a carteira de ninguém; cada ativo confirmado na hora; rodar de novo pede só o que falta; DE-4). `cleanup` apaga o que venceu e não serve mais (sessões, desafios do 2FA, links de redefinição e convites com mais de 30 dias de vencidos ou usados); a API já roda a mesma limpeza sozinha a cada `AUTH_CLEANUP_INTERVAL_MINUTES` (`api/maintenance.py`); o comando fica para rodar à mão. `reset-link <e-mail> --base-url <endereço>`: link de redefinição de senha de uso único (30 min), com o token depois do `#` e registro na auditoria (ADR 0010, runbook `password-reset.md`). Backup (runbook `backup-restore.md`): `backup-keygen` (chave privada num arquivo novo, fora do repositório e da pasta de backups), `backup` (dump cifrado e autenticado em `BACKUP_DIR`, retenção 7/4/12 com avisos), `backup-check` (confere a origem e restaura num container descartável sem rede) e `backup-restore --yes` (restaura por stdin num banco vazio, sem arquivo em claro). `cleanup` também apaga a auditoria com mais de `AUDIT_RETENTION_DAYS` dias (D3). `backup` com `BACKUP_COPY_DIR` grava uma segunda cópia do arquivo já cifrado, fora do repositório e com a mesma retenção (`copy_folder`, `run_copy`; falha da cópia vira aviso). `rotate-master-key --yes`: troca a `APP_MASTER_KEY` (pede a nova sem eco, exige `APP_HASH_KEY` certa, recusa com outras conexões no banco salvo `--force`, `rotate_keys` numa transação; runbook `key-rotation.md`). `backup` confere antes a `APP_HASH_KEY` (`check_hash_key`). A pasta da cópia não pode ficar dentro da `BACKUP_DIR` nem contê-la. `disable-2fa <e-mail> --yes` desliga a segunda etapa de quem perdeu o celular e os códigos (encerra as sessões e registra na atividade); `db-role` cria ou atualiza o papel de execução do banco (`--if-configured`: sem ele no `.env`, não faz nada). |
| `__init__.py` | — | Define `__version__`, exibida no `/health`. |
| `py.typed` | — | Marca o pacote como tipado (PEP 561) para o mypy. |

## Regra de dependência

- `domain` → não importa nenhum outro pacote do projeto nem framework.
- `application` → importa `domain` e as **portas** (Protocols) definidas no domínio.
- `adapters` → implementam as portas; podem importar `domain` e `core`.
- `api` → importa `application`, `core` e schemas; nunca acessa o banco diretamente.
- `core` → não importa `api`, `application` nem `adapters`.

Cada subpasta tem o próprio README com o detalhe dos arquivos.

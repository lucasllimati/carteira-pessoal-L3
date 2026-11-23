# Backup cifrado e teste de restauração: plano

Item 14 da lista aprovada pelo dono em 23/11 ("Sim, implemente tudo"). Antes, o runbook `backup-restore.md` era só um esqueleto: se o disco falhasse, perdia-se tudo.

## Decisões

- **Comandos do administrador** (`carteira.admin`), na máquina do servidor:

  ```bash
  uv run python -m carteira.admin backup-keygen --out D:\chave-backup.txt
  uv run python -m carteira.admin backup
  uv run python -m carteira.admin backup-check <arquivo> --identity D:\chave-backup.txt
  ```

- **Dump dentro do container do banco:** `docker exec -i <container> pg_dump --format=custom`, então o Windows não precisa ter o PostgreSQL instalado. O container padrão é o serviço `db` do `docker compose`, e `--container` troca.
- **Cifra `age` (X25519) com a biblioteca `pyrage`**, do woodruffw (Trail of Bits). O projeto não implementa primitiva de cifra.
  - O backup é cifrado para uma **chave pública** (`BACKUP_AGE_RECIPIENT`, no `.env`). A chave privada é gerada uma vez e guardada **fora da máquina** (pendrive, gerenciador de senhas). Assim, quem tem acesso ao computador e à pasta de backups não lê os backups.
  - Sem a chave pública configurada, o comando recusa: nunca grava dump em claro.
- **Destino:** `BACKUP_DIR` (por exemplo, uma pasta sincronizada com a nuvem ou um disco externo).
  - Arquivo `carteira-AAAAMMDDTHHMMSSZ.dump.age`, gravado primeiro num temporário e depois renomeado, para nunca sobrar meio arquivo.
- **Retenção:** 7 diários, 4 semanais e 12 mensais.
  - Fica o mais recente de cada um dos últimos 7 dias com backup, de cada uma das últimas 4 semanas ISO e de cada um dos últimos 12 meses.
  - O resto da pasta que siga o padrão do nome é apagado. Outros arquivos nunca são tocados.
- **Conferência (`backup-check`):** decifra, restaura num banco temporário dentro do container (`carteira_restore_check`), conta as linhas das tabelas principais, confere a versão da migração e apaga o banco temporário.
- **A `APP_MASTER_KEY` não vai no backup** e precisa da sua própria cópia guardada. Sem ela, os campos cifrados do banco restaurado (2FA, chaves de dados das pessoas) não abrem. O runbook diz isso em destaque.
- **Agendamento:** Agendador de Tarefas do Windows, uma vez por dia (comando pronto no runbook).

## Tarefas

1. `core/backup.py` (puro e testado):
   - nome do arquivo e data a partir do nome;
   - retenção;
   - cifrar, decifrar e gerar chave.
2. `admin.py`: `backup-keygen`, `backup` e `backup-check`, com o dump, a restauração e a contagem via `docker exec`; teste de integração com o Postgres de teste.
3. `Settings`: `backup_dir` e `backup_age_recipient`; atualizar o `.env.example`.
4. Docs:
   - runbook reescrito com agendamento e o teste mensal;
   - threat model;
   - READMEs.

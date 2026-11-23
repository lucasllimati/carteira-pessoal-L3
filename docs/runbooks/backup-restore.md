# Backup cifrado e restauração

O banco tem tudo: lançamentos, proventos, imposto, contas da família. Sem backup, um disco que falhe leva tudo. Este runbook monta o backup diário cifrado e o teste mensal de restauração. Os comandos vivem em `carteira.admin` e o plano está em `docs/plans/2026-11-23-encrypted-backup.md`.

## Antes de tudo: as duas chaves que você precisa guardar

| O quê | Onde fica | Sem ela |
|---|---|---|
| **Chave privada dos backups** (`AGE-SECRET-KEY-...`) | **Fora do computador**: gerenciador de senhas e um pendrive | Os backups não abrem. Ninguém consegue recuperar. |
| **`APP_MASTER_KEY`** (no `.env`) | Copie para o gerenciador de senhas | O banco restaurado abre, mas o 2FA e os campos cifrados de cada pessoa não abrem. |

O backup é cifrado para a chave **pública** (`age1...`). Por isso, quem tiver acesso a este computador ou à pasta dos backups não consegue lê-los.

## Configurar (uma vez)

1. Gere o par de chaves, gravando a privada direto no pendrive:

   ```bash
   uv run python -m carteira.admin backup-keygen --out E:\chave-backup-carteira.txt
   ```

   O comando nunca sobrescreve um arquivo existente. Guarde o arquivo também no gerenciador de senhas e não deixe cópia no disco do computador.

2. No `.env`, acrescente (você mesmo edita o `.env`):

   ```dotenv
   BACKUP_AGE_RECIPIENT=age1...        # a chave pública que o comando mostrou
   BACKUP_DIR=D:\Backups\Carteira      # disco externo ou pasta sincronizada com a nuvem
   ```

3. Faça o primeiro backup, com o banco no ar (`docker compose up -d db`):

   ```bash
   uv run python -m carteira.admin backup
   ```

   Ele grava `carteira-AAAAMMDDTHHMMSSZ.dump.age` em `BACKUP_DIR`. O arquivo só aparece com esse nome depois de completo.

## Backup diário (Agendador de Tarefas do Windows)

No PowerShell, na raiz do projeto, troque o caminho e rode uma vez:

```powershell
schtasks /Create /TN "Carteira - backup" /SC DAILY /ST 03:00 /F `
  /TR "cmd /c cd /d C:\caminho\do\carteira-pessoal-L3 && uv run python -m carteira.admin backup >> %LOCALAPPDATA%\carteira-backup.log 2>&1"
```

- O computador precisa estar ligado e o Docker Desktop aberto no horário. Se não estiver, o próximo dia cobre.
- **Retenção automática:** a cada backup ficam o mais recente de cada um dos últimos 7 dias, de cada uma das últimas 4 semanas e de cada um dos últimos 12 meses. O resto com o padrão `carteira-*.dump.age` é apagado; outros arquivos da pasta nunca são tocados.
- O log (`carteira-backup.log`) guarda só o resultado e a contagem, nunca dados.

## Teste de restauração (todo mês, 2 minutos)

Com o pendrive da chave conectado:

```bash
uv run python -m carteira.admin backup-check "D:\Backups\Carteira\carteira-20261123T030000Z.dump.age" --identity E:\chave-backup-carteira.txt
```

O comando:

1. decifra o backup;
2. restaura num banco temporário (`carteira_restore_check`) dentro do mesmo container;
3. mostra quantas pessoas, carteiras, lançamentos, proventos, investimentos e eventos de auditoria o backup tem, e a versão da migração;
4. apaga o banco temporário, mesmo se algo falhar.

Confira se os números fazem sentido e anote a data e o resultado aqui embaixo. "ATENÇÃO" na migração quer dizer que o backup é de antes da última atualização do código. Isso é normal para backups antigos; depois de restaurar, rode as migrações.

| Data | Arquivo | Resultado |
|---|---|---|
| | | |

## Restaurar de verdade (perdi o banco)

1. Suba um banco vazio: `docker compose up -d db`.
2. Decifre e restaure por cima do banco vazio. É o mesmo passo do teste, mas no banco do app:

   ```bash
   uv run python -m carteira.admin backup-decrypt "D:\Backups\Carteira\ARQUIVO.dump.age" --identity E:\chave-backup-carteira.txt --out restaurar.dump
   docker compose cp restaurar.dump db:/tmp/restaurar.dump
   docker compose exec db pg_restore --no-owner --no-privileges --exit-on-error -U carteira -d carteira /tmp/restaurar.dump
   docker compose exec db rm /tmp/restaurar.dump
   ```

   Apague `restaurar.dump` do disco logo depois: ele está **sem cifra**.
3. Ponha no `.env` a **mesma** `APP_MASTER_KEY` de antes.
4. Rode `uv run alembic -c apps/api/alembic.ini upgrade head` e suba a API.

## Rotação da chave mestra (pendente)

1. Gerar a nova chave; recifrar as chaves de usuário (envelope) com a nova; os dados não precisam ser recifrados.
2. Atualizar o segredo do ambiente; revogar a antiga após validação.

Ainda não há comando para isso (roadmap).

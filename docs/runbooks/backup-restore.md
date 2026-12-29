# Backup cifrado e restauração

O banco tem tudo: lançamentos, proventos, imposto, contas da família. Sem backup, um disco que falhe leva tudo. Este runbook monta o backup diário cifrado, o teste mensal e a restauração. Os comandos vivem em `carteira.admin` e o plano está em `docs/plans/2026-11-23-encrypted-backup.md`.

## Antes de tudo: as duas chaves que você precisa guardar

| O quê                                                                         | Onde fica                                                                                                                    | Sem ela                                                                                                                                                                           |
| ----------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Chave privada dos backups** (arquivo `.agekey`, linha `AGE-SECRET-KEY-...`) | **Fora do computador**: pendrive e gerenciador de senhas. Nunca dentro do projeto nem da pasta de backups (o comando recusa) | Os backups não abrem. Ninguém consegue recuperar.                                                                                                                                 |
| **`APP_MASTER_KEY`** e, se existir, **`APP_HASH_KEY`** (no `.env`)            | Copie para o gerenciador de senhas                                                                                           | O backup não é aceito (ele é autenticado pela `APP_HASH_KEY`, ou pela `APP_MASTER_KEY` quando ela está vazia) e, restaurado, o 2FA e os campos cifrados de cada pessoa não abrem. |

Como funciona a proteção:

- **Cifra:** o backup é cifrado para a chave **pública** (`age1...`). Quem tiver o computador ou a pasta dos backups não consegue lê-los.
- **Autenticação:** dentro de cada backup vai uma assinatura (HMAC) feita com a `APP_HASH_KEY` (ou a `APP_MASTER_KEY`, se a primeira estiver vazia). Ela não muda quando a chave mestra é trocada. Conferir e restaurar recusam arquivos sem essa assinatura. Um backup forjado por quem só tem a chave pública nunca chega ao banco.

## Configurar (uma vez)

**O jeito rápido:** com o Docker aberto e o pendrive no computador, rode `pnpm backup:setup` na pasta do projeto. Ele pergunta onde gravar os backups e onde guardar a chave, preenche o `.env`, faz o primeiro backup e já o confere. Depois, feche e abra o app: ele faz um backup por dia sozinho, enquanto estiver ligado. À mão, o caminho é este:

1. Gere o par de chaves, gravando a privada direto no pendrive:

   ```bash
   uv run python -m carteira.admin backup-keygen --out E:\chave-backup-carteira.agekey
   ```

   O comando nunca sobrescreve um arquivo existente. Guarde o arquivo também no gerenciador de senhas.

2. No `.env`, acrescente (você mesmo edita o `.env`):

   ```dotenv
   BACKUP_AGE_RECIPIENT=age1...        # a chave pública que o comando mostrou
   BACKUP_DIR=D:\Backups\Carteira      # disco externo ou pasta sincronizada com a nuvem
   ```

3. Faça o primeiro backup, com o banco no ar (`docker compose up -d db`):

   ```bash
   uv run python -m carteira.admin backup
   ```

   O backup é gravado em `BACKUP_DIR` com o nome `carteira-AAAAMMDDTHHMMSSZ.dump.age`.
   - O horário no nome é em **UTC**. Um backup às 03:00 de Brasília vira `T060000Z`.
   - O arquivo só aparece com esse nome depois de completo.

## Segunda cópia (opcional)

Desligada por padrão. Ligue para ter o backup também em outro lugar: outro disco, um pendrive que fica conectado ou uma pasta sincronizada com a nuvem. No `.env`:

```dotenv
BACKUP_COPY_DIR=E:\Backups\Carteira-copia
```

- **O que vai:** o mesmo arquivo `.dump.age`, já cifrado, copiado byte a byte. Nada é decifrado.
- **Onde pode ficar:** fora do repositório do projeto e numa pasta diferente da `BACKUP_DIR`. O comando recusa os dois casos antes de fazer o dump. A chave privada do `backup-keygen` também não pode ir para essa pasta.
- **Retenção:** a mesma da pasta principal (7 diários, 4 semanais, 12 mensais), aplicada à cópia a cada backup. No `--keep-all`, nada é apagado nas duas pastas.
- **Se a cópia falhar** (disco desconectado, sem espaço): o backup principal fica gravado e a saída mostra um **AVISO**. Confira no log da tarefa.
- **Teste:** no teste mensal, alterne entre um arquivo da pasta principal e um da cópia.

## Backup diário

Com `BACKUP_DIR` e `BACKUP_AGE_RECIPIENT` no `.env`, a API confere de meia em meia hora e faz um backup quando o mais novo da pasta tem 20 horas ou mais. Não precisa de mais nada. Falha aparece no log como `periodic job failed` e, passados 7 dias, na Visão geral.

### Pelo Agendador de Tarefas do Windows (opcional)

Só vale a pena se o app costuma ficar fechado: a tarefa roda sem ele. As duas formas convivem.

No PowerShell, troque o caminho e rode uma vez:

```powershell
schtasks /Create /TN "Carteira - backup" /SC DAILY /ST 03:00 /F `
  /TR "cmd /c cd /d C:\caminho\do\carteira-pessoal-L3 && uv run --frozen python -m carteira.admin backup >> %LOCALAPPDATA%\carteira-backup.log 2>&1"
```

- **Quando roda:** a tarefa roda **só com você logado**, com o computador ligado e o Docker Desktop aberto. Se não rodar num dia, o próximo cobre.
- **Se falhar:** o app avisa na Visão geral quando o backup mais novo passa de 7 dias. O motivo fica no fim de `%LOCALAPPDATA%\carteira-backup.log`.
- **Antes de migrar:** o `pnpm start:all` faz um backup sozinho quando há migração nova, sem apagar os antigos (`backup --keep-all`).
- **Branch:** o backup roda o código que estiver na pasta. Deixe-a na `main`, não num branch em desenvolvimento.
- **Retenção automática:** a cada backup ficam o mais recente de cada um dos últimos 7 dias, de cada uma das últimas 4 semanas e de cada um dos últimos 12 meses, no horário de Brasília.
  - Só arquivos com o padrão `carteira-*.dump.age` são apagados. Outros arquivos da pasta nunca são tocados.
  - Arquivos com data no futuro (relógio errado ou vindos de outra máquina) não são apagados e aparecem como **AVISO** na saída.
  - Se um arquivo antigo estiver preso pela sincronização, o backup novo é gravado mesmo assim e a saída avisa.

## Teste de restauração (todo mês, 2 minutos)

Com o pendrive da chave conectado:

```bash
uv run python -m carteira.admin backup-check "D:\Backups\Carteira\carteira-20261123T060000Z.dump.age" --identity E:\chave-backup-carteira.agekey
```

O comando:

1. decifra o backup e confere que ele foi gerado por este servidor;
2. sobe um PostgreSQL **descartável e sem rede** (não toca no banco do app);
3. restaura o backup nele;
4. mostra quantas pessoas, carteiras, lançamentos, proventos, investimentos e eventos de auditoria o backup tem, e a versão da migração;
5. apaga o container, mesmo se algo falhar.

As contagens cobrem **todas** as tabelas do backup (as que o backup ainda não tem, por ser antigo, simplesmente não aparecem).

Confira se os números fazem sentido. "ATENÇÃO" na migração quer dizer que o backup é de antes da última atualização do código. Isso é normal para backups antigos.

Registre só **data, arquivo e OK/falha** (nunca as contagens, que dizem quantas pessoas e lançamentos a família tem):

| Data | Arquivo | OK? |
| ---- | ------- | --- |
|      |         |     |

### Lembrete do mês

Para não esquecer, crie uma vez um lembrete no Agendador de Tarefas. Ele só mostra uma mensagem no dia 1 de cada mês, às 10:00. Não roda o teste nem lê a chave. O `msg` existe no Windows Pro; no Home, use a agenda do celular:

```powershell
schtasks /Create /TN "Carteira - testar restauracao" /SC MONTHLY /D 1 /ST 10:00 /F `
  /TR "msg %USERNAME% Carteira: teste a restauracao do backup (docs/runbooks/backup-restore.md)"
```

Pegue o backup **mais novo** de `BACKUP_DIR`. Uma vez por trimestre, teste também um backup mensal antigo, para ver se a retenção guarda arquivos que ainda abrem.

**Se o teste falhar:** não apague nenhum backup. Rode o `backup` na hora e teste o arquivo novo:

- se o novo passar, o problema era só aquele arquivo. Anote na tabela;
- se o novo também falhar, os backups não estão servindo. Confira a chave do pendrive (é a par da `BACKUP_AGE_RECIPIENT`?), a `APP_MASTER_KEY` do `.env` e se o Docker está aberto. Até resolver, não rode migração nem apague dados.

## Restaurar de verdade (perdi o banco)

A restauração manda o backup direto para o banco, sem gravar nada em claro no disco, e **só roda num banco vazio**. Ela acontece em uma transação só: se falhar no meio, o banco continua vazio e dá para tentar de novo sem apagar nada.

Primeiro, ponha no `.env` a **mesma** `APP_MASTER_KEY` de antes: conferir e restaurar precisam dela. Não use `pnpm start:all` antes de restaurar: ele cria as tabelas.

1. Rode antes o `backup-check` no arquivo escolhido.
2. Deixe o banco vazio. Escolha um dos caminhos:
   - **Disco novo ou volume perdido:** `docker compose up -d db` já cria um banco vazio.
   - **Banco antigo ainda existe e você quer substituí-lo** (apaga tudo do banco atual):

     ```bash
     docker compose down
     docker volume rm carteira-pessoal-l3_pgdata
     docker compose up -d db
     ```

     Não suba a API antes de restaurar: ela não cria tabelas, mas as migrações sim.
3. Restaure:

   ```bash
   uv run python -m carteira.admin backup-restore "D:\Backups\Carteira\ARQUIVO.dump.age" --identity E:\chave-backup-carteira.agekey --yes
   ```

   O comando usa o usuário e o banco do `.env` (`POSTGRES_USER` e `POSTGRES_DB`).

4. Rode `uv run alembic -c apps/api/alembic.ini upgrade head` e suba a API.
5. **LGPD:** se alguém apagou a conta depois da data desse backup, a conta voltou com a restauração. Apague de novo, em Conta e privacidade ou pedindo à pessoa. Os backups guardam contas apagadas por até 12 meses: depois disso, elas saem pela retenção.

## Troca da chave mestra

Passo a passo em [key-rotation.md](key-rotation.md) (`python -m carteira.admin rotate-master-key`). Os backups são assinados pela `APP_HASH_KEY`, que não muda na troca: os de antes continuam aceitos. Um backup restaurado de antes da troca volta com os dados na chave antiga; o runbook explica como trazê-lo para a nova.

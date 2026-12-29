# Trocar a chave mestra (`APP_MASTER_KEY`)

A `APP_MASTER_KEY` embrulha a chave de dados (DEK) de cada pessoa, e a DEK cifra os campos sensíveis: segredo do 2FA, descrições e observações dos lançamentos, final da conta, nomes das previsões, descrições dos lançamentos recorrentes e textos das regras. Troque a chave mestra uma vez por ano, ou na hora se ela pode ter vazado (`.env` copiado, print, computador perdido). Leva uns 10 minutos.

O comando `rotate-master-key` faz a troca no banco:

- **cifra de novo tudo:** para cada pessoa, gera uma DEK nova, decifra cada campo com a antiga e cifra de novo com a nova; a DEK nova vai embrulhada pela chave nova;
- **tudo numa transação:** se um valor não abrir, nada muda e o banco fica como estava;
- **pode rodar de novo:** quem já está na chave nova é pulado.

## Por que existe a `APP_HASH_KEY`

Alguns valores não são cifrados, e sim guardados como HMAC: as chaves que evitam importar o mesmo lançamento duas vezes, o número da conta, os códigos de recuperação do 2FA e a assinatura dos backups. Um HMAC não pode ser refeito sem o valor original, que o banco não tem.

Por isso a chave desses HMACs fica **fixa**: é a `APP_HASH_KEY`. Vazia, ela é a própria `APP_MASTER_KEY` (como sempre foi). Na primeira troca, você copia o valor atual da mestra para a `APP_HASH_KEY`, e ela não muda mais.

| Chave            | O que protege                                                                         | Muda na troca? |
| ---------------- | ------------------------------------------------------------------------------------- | -------------- |
| `APP_MASTER_KEY` | As DEKs e, por elas, os campos cifrados                                               | Sim            |
| `APP_HASH_KEY`   | HMACs (deduplicação, número da conta, códigos de recuperação, assinatura dos backups) | Não            |

Sem `APP_HASH_KEY`, o comando recusa a troca. Se rodasse, os HMACs passariam a usar a chave nova: importações duplicadas, códigos de recuperação recusados e backups antigos rejeitados.

O comando também confere se a `APP_HASH_KEY` é a **certa**. No fim de cada troca, ele grava no banco uma impressão dela (tabela `key_checks`: um HMAC de um texto fixo, que não revela a chave). Antes da primeira troca não há impressão, e a `APP_HASH_KEY` precisa ser igual à `APP_MASTER_KEY`. O `admin backup` faz a mesma conferência e recusa o backup se a chave estiver errada, por exemplo se a linha `APP_HASH_KEY` sumir do `.env`.

## Passo a passo

Rode tudo na máquina do servidor, a partir da raiz do projeto, com o mesmo `.env` da API.

1. **Backup antes:** com o banco no ar, rode `uv run python -m carteira.admin backup` e confira o arquivo com `backup-check` ([backup-restore.md](backup-restore.md)).

2. **Primeira troca só:** no `.env`, ponha a `APP_HASH_KEY` com o **valor atual** da `APP_MASTER_KEY`:

   ```dotenv
   APP_HASH_KEY=<o mesmo valor que está hoje em APP_MASTER_KEY>
   ```

   Nas trocas seguintes, a `APP_HASH_KEY` já existe: não mexa nela.

3. **Pare a API** (feche o `pnpm start:all` ou o processo do `uvicorn`). O comando recusa a troca enquanto houver outras conexões no banco. Com a API no ar, um pedido que já abriu a chave antiga poderia gravar um valor depois da troca, e esse valor ficaria ilegível para sempre. Só use `--force` se tiver certeza de que nada está gravando (por exemplo, uma conexão do pgAdmin aberta e parada).

4. **Gere a chave nova.** Ela aparece só no seu terminal:

   ```bash
   uv run python -c "import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())"
   ```

   Guarde-a no gerenciador de senhas **antes** do próximo passo.

5. **Troque no banco.** O comando pede a chave nova sem mostrá-la na tela; cole e tecle Enter. Ela nunca vai por argumento, que ficaria no histórico do terminal.

   ```bash
   uv run python -m carteira.admin rotate-master-key --yes
   ```

   A saída diz quantas pessoas e quantos campos foram cifrados de novo. Se aparecer "não abre nem com a chave atual nem com a nova", nada mudou: a `APP_MASTER_KEY` do `.env` não é a que cifrou os dados. Ache a certa antes de seguir.

6. **Troque o `.env`:** ponha a chave nova em `APP_MASTER_KEY`. A `APP_HASH_KEY` continua como está.

7. **Suba a API e confira:**
   - em Finanças, os lançamentos aparecem com descrição;
   - quem tem 2FA entra com o código do aplicativo;
   - rode `backup` e `backup-check` no arquivo novo.

8. **A chave antiga:** guarde-a no gerenciador de senhas, marcada como antiga, até que o backup mais velho seja posterior à troca (até 12 meses pela retenção). Depois, apague.

## Se algo der errado

- **Rodei o comando e esqueci de trocar o `.env`:** Finanças e o 2FA avisam que a chave mudou e não abrem. Ponha a chave nova no `.env` e reinicie a API; nada se perdeu.
- **"Há outras conexões no banco":** a API (ou outra ferramenta) ainda está conectada. Pare-a e rode de novo. Nada foi alterado.
- **"A APP_HASH_KEY não é a que gerou os HMACs":** a `APP_HASH_KEY` do `.env` está errada ou sumiu. Ponha de volta o valor guardado no gerenciador de senhas (na primeira troca, é a mestra antiga). Nada foi alterado.
- **Restaurei um backup de antes da troca:** os dados restaurados estão na chave antiga. Ponha a antiga na `APP_MASTER_KEY`, rode `rotate-master-key --yes` com a nova e volte o `.env` para a nova. A assinatura do backup continua valendo, porque a `APP_HASH_KEY` não mudou.
- **Perdi a chave nova antes de trocar o `.env`:** restaure o backup do passo 1 com a chave antiga no `.env` ([backup-restore.md](backup-restore.md)).

## Se a chave mestra vazou

Na primeira troca, a `APP_HASH_KEY` recebe o valor da mestra antiga. Se você troca **porque a mestra vazou**, a chave dos HMACs continua sendo a chave vazada. Quem tiver essa chave e uma cópia do banco pode:

- testar códigos de recuperação do 2FA por força bruta, fora do app;
- forjar a assinatura de um backup, que passaria no `backup-check` e no `backup-restore`;
- testar palpites de número de conta e de lançamento (não decifra nada).

Não há comando para trocar a `APP_HASH_KEY`. Até haver, além da troca da mestra:

1. peça a quem tem 2FA para gerar códigos de recuperação novos (Conta e privacidade). Os antigos continuam valendo até lá;
2. restaure só backups que você mesmo gerou, conferindo a data e o tamanho com o log da tarefa. Nunca restaure um arquivo de origem desconhecida;
3. se também vazou uma cópia do banco, troque as senhas da família (Conta e privacidade).

## O que a troca não faz

- Não muda a `APP_HASH_KEY`. Trocá-la exigiria gerar códigos de recuperação novos para todos, recusar os backups antigos e aceitar que a próxima importação de cada extrato repita lançamentos.
- Não decifra nem regrava backups antigos. Eles continuam cifrados com a chave age e abrem com a chave mestra da época.

## Custo com comprovantes

Os comprovantes de Finanças (até 2 MB cada, até 500 por pessoa) e as notas das garantias também são cifrados de novo. A troca lê e regrava 50 valores por vez, então a memória fica em torno de 100 MB no pior caso. O tempo e o WAL crescem com o total guardado, porque tudo vai numa transação só.

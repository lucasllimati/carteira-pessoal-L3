# ADR 0038: avisos no celular por Web Push, sem conteúdo

- **Status:** Aceito
- **Data:** 2026-12-26
- **Decisores:** dono do projeto, que pediu em 2026-12-26 o aviso com o app fechado.

## Contexto

A Agenda e a Visão geral mostram o que vence, mas só para quem abre o app. Avisar com ele fechado exige um servidor de fora (Google, Apple, Mozilla ou Microsoft, conforme o navegador), e a regra do projeto é que nada sai do computador sem a pessoa pedir.

## Decisão

- **Web Push**, ligado aparelho por aparelho em Conta. Sem conta nova nem aplicativo de terceiro.
- **Aviso sem conteúdo:** o servidor de fora só entrega um toque. O service worker busca o texto na Carteira, com a sessão da pessoa; sem ela, mostra um texto genérico. Dispensa cifrar mensagem e guardar as chaves do aparelho.
- **Texto sem valores**, porque aparece com o celular bloqueado.
- **Chave de assinatura** (VAPID) derivada da chave dos HMACs, que não muda na troca da mestra: nada novo no `.env`.
- **Destino numa lista fechada**, por https e sem redirecionamento.
- **Uma conferência por dia**, das 9h em diante, na tarefa periódica da API: DARF e faturas a 3 dias, no dia e até 5 dias depois. Cada aviso sai uma vez; se nenhum aparelho recebeu, tenta no dia seguinte.
- **Mais três avisos (2026-12-26):** o fechamento do mês (do dia 1 ao 5), o backup com mais de uma semana (uma vez por semana, a todos com aparelho ligado, como a faixa da Visão geral) e, na hora, cada entrada na conta, também no aparelho de quem entrou. O envio do aviso de entrada roda depois da resposta: não atrasa o login nem revela quem tem aparelho ligado.
- **Banco para renovar (2026-12-27):** com o Open Finance ligado, a conferência do dia pergunta à Pluggy se cada autorização vale. Avisa quando faltam até 7 dias e, uma vez por semana, quando acabou. O nome do banco só vai no texto de quem ligou os detalhes.
- **Mais dois avisos (2026-12-26):** a garantia que acaba em até 30 dias (uma vez) e a hora de reler por que comprou um ativo. O nome do produto aparece no aviso, como já acontece com o do cartão.
- **O mesmo service worker recebe arquivos (2026-12-26):** no "Compartilhar" do Android, ele guarda o arquivo só na memória e abre `/receber`. Trata um único caminho (`POST /receber/arquivo`), não usa cache e não envia nada: a pessoa escolhe o destino e confere antes de gravar.
- **Preço teto e P/VP** só com uma segunda escolha, que diz que os códigos vão ao Yahoo; uma vez por mês por ativo.

## Consequências

- Com o computador desligado, não há aviso. Ligado mais tarde, confere ao subir.
- Com `AUTH_CLEANUP_INTERVAL_MINUTES=0`, as tarefas periódicas e os avisos ficam desligados.
- Trocar a `APP_HASH_KEY` obriga a ligar os avisos de novo.
- No iPhone, só com o app na Tela de Início e por https.
- **Dólar (2026-12-27):** a pessoa escolhe um valor e o app avisa, no máximo uma vez por mês, quando a PTAX de venda chega nele ou abaixo. A consulta ao Banco Central não leva dado da pessoa.

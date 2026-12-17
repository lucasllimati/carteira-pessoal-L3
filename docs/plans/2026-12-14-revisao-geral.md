# Revisão geral de 2026-12-14

Revisão por papéis depois dos PRs #290 a #298 (seção 8 de `2026-12-11-padronizacao-e-historia.md`). Rodaram seis papéis: usuário final, UX/UI, consultor de investimentos, analista de dados, QA e engenheiro de dados. Todos só leram o código. O QA também rodou os testes: Vitest 664 OK e pytest de domínio 711 OK.

Os achados de gravidade alta foram conferidos no código antes de entrar aqui. Os repetidos entre papéis viraram uma linha só, e a coluna "Quem" mostra todos os papéis que apontaram o mesmo achado.

Legenda:

- **Gravidade:** alta, média ou baixa.
- **Esforço:** P (pequeno, até meio dia), M (médio, um PR), G (grande, vários PRs ou decisão de modelo).
- **Papéis:** U = usuário final, UX = UX/UI, C = consultor, DA = analista de dados, QA = QA, DE = engenheiro de dados.

## 1. Já corrigido no PR #302

| Achado | Quem |
| --- | --- |
| A frase da Visão geral contava ativos no teto só na moeda da tela, mas o alerta conta todos. Agora as duas usam `belowCeiling`. Com valores ocultos, a frase não mostra mais a contagem. | QA, UX |
| A frase falava "a bolsa subiu". Agora diz "sua carteira na bolsa…" e "no preço teto ou abaixo". | U, UX |
| As chaves de "Primeiros passos" valiam para todas as pessoas e carteiras do navegador. Agora são separadas por pessoa e por carteira. O passo mostra "Posições", e as metas só são lidas quando o cartão está aberto. | QA, UX |
| "Repetir última compra": o nome acessível e o texto visível eram diferentes, e o modal não avisava para conferir a compra. Agora o modal tem a faixa "Nova compra igual à de {data}…". | UX, U |
| O botão de ocultar tinha um nome acessível fixo. O aviso dizia "no topo" sem nomear o botão, e havia três redações diferentes. As três foram unificadas. | UX |
| Apagar uma meta não pedia confirmação. Os dois ritmos se contradiziam sem explicação, e faltava um link para o simulador. | UX, C |
| O simulador não dizia de onde vinha o aporte mensal nem que os campos são exemplos. | UX, U, C |
| O selo de alerta de preço não aparecia em "Mais" no celular, e o texto tinha pouco contraste. | UX |
| O subtotal da agenda incluía proventos estimados sem avisar. | UX, QA |
| `ColumnChart` com valores ocultos não tinha teste. | QA |

## 2. Top 10 do que falta

| # | Achado | Quem | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- | --- | --- |
| 1 | Três motores de "o que comprar" dão respostas diferentes: `lib/analysis.ts:187-204`, `dashboard-cards` 118-161 e `contribution.ts` mais o plano de `allocation.py`. | C | alta | M | Uma fonte só, no backend (`allocation.py`), consumida pelas três telas. |
| 2 | "Patrimônio" aparece em três bases (investido, líquido e histórico a custo) e "ganho/valorização" em cinco contas. | DA, C | alta | G | Glossário de métricas com um nome por conta. Renomear "Valorização do ano" para "Resultado (preço + vendas)" e "Patrimônio no fim do mês" para "Investido no fim do mês". |
| 3 | O peso de cada ativo usa só as posições, o peso da classe inclui renda fixa e a distribuição usa o custo. | C | alta | M | Peso consolidado (bolsa + renda fixa, a mercado) numa função só. |
| 4 | O ritmo real conta só a bolsa, mas o ponto de partida inclui a renda fixa. Sem histórico, usa R$ 1.000 sem dizer que é exemplo (o aviso entrou no #302). `goalArrival` mistura custo e mercado, e a janela é de 11 meses. | DA, C, QA | alta | M | Ritmo com todas as classes (ou rótulo "só bolsa"), janela de 12 meses cheios e o mesmo critério de valor dos dois lados. |
| 5 | O convite para ligar cotações aparece em 6 lugares, com 3 rótulos. Em "Quanto a bolsa rendeu" (`app/returns-snapshot.tsx:45-48`), o botão liga as cotações sem o aviso de privacidade que outras telas mostram. | UX | alta | M | Um componente `QuotesInvite` com o mesmo texto e o mesmo aviso nos 6 lugares. |
| 6 | Importar uma venda sem a compra só gera erro. Não há "Lançar a compra que falta" nem ajuda da B3 perto do envio. | U | alta | M | Botão no erro que abre o lançamento já preenchido e link para a ajuda da B3. |
| 7 | O aviso de DARF não explica o que é nem por que "pode estar incompleto" (`components/darf-attention.tsx`). | U | alta | P | Uma frase de explicação e o link para o glossário e para o mês. |
| 8 | O glossário não tem CDI, JCP, data com, DY, YoC, IRPF, IRRF, FII, ETF e BDR, e o "?" aparece em poucos lugares. | U | alta | M | Completar o glossário e pôr o "?" nas siglas das telas principais. |
| 9 | O simulador usa 10% nominal e inflação 0 por padrão (`components/simulator-card.tsx:102-103`). | C, U | alta | P | Padrão com o CAGR realizado (quando houver histórico) e IPCA de 12 meses, mais atalhos para poupança e CDI. |
| 10 | O teste ponta a ponta (`scripts/e2e/test_flows.py`) cobre login, importação, posições e DARF, mas não o isolamento entre pessoas nem o modo de ocultar valores. | QA | alta | G | Dois testes e2e: a pessoa B não vê o recurso de A (404) e ocultar valores esconde os números em todas as telas. |

Logo abaixo do top 10, por risco antes de liberar para a família:

- **DE-1:** conexão do banco presa durante a chamada ao Yahoo.
- **DE-6:** a importação pula linhas excluídas sem avisar.

## 3. Achados por área

### Produto e números (consultor, analista de dados)

| Achado | Quem | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- | --- |
| A média de proventos de 12 meses divide por 12 incluindo o mês em curso. O cartão mostra duas médias, e a frase compara um mês parcial com um mês cheio. | DA, C | média | M | Janela de 12 meses fechados em todas as telas e "mês em curso" separado. |
| O gasto médio usa janelas de 3, 5 e 11 meses em telas diferentes. | DA | média | M | Uma janela só (os 12 meses fechados) e o rótulo dizendo qual é. |
| A comparação ano a ano junta mês parcial com mês cheio, e a série inclui proventos a receber. | DA | média | P | Feito: o ano de hoje compara só os meses fechados, e o "a receber" saiu do total do ano. |
| O DY conta ativos já vendidos e não há YoC. | DA, C | média | M | DY só das posições atuais e YoC sobre o custo. |
| A categoria "Investimentos" de Finanças entra como gasto. Um depósito em renda fixa aparece como "Dinheiro novo". | DA | média | M | Categoria neutra (fora de gasto e de receita) e nomes de "dinheiro novo" unificados. |
| A cobertura da reserva inclui valor bloqueado, e há duas coberturas diferentes. | C, DA | média | P | Só o valor com liquidez e uma conta só. |
| O selo de oportunidade usa cotação velha, mesmo em carteira de acompanhamento, e se ancora no PM. | C | média | P | Feito: cotação parada há mais de 7 dias não conta no selo, e a oportunidade mostra a data dela. O selo já usa só o preço teto e a carteira aberta. |
| Não existe faixa de risco, e os limites por classe ficam vazios. | C | média | M | Feito: três perfis em Análise > Risco preenchem os limites, e o cartão avisa quando uma meta passa do limite. |
| Não há meta Brasil × exterior. | C | média | G | **Feito em 2026-12-16:** meta de exterior em Posições (`RegionTargetCard`). |
| A queda assusta quando o histórico é curto. | C | média | P | Com menos de 12 meses, dizer que é pouco tempo para comparar. |
| Falta "E se eu vender?" (resultado, IR e novo peso). | C | média | G | Feito: botão em Posições, `POST /tax/simulate-sale`. |
| As barras da Visão geral escalam pelo maior valor, e o ganho é só da bolsa. | C | baixa | P | Feito: a barra de cada classe e de cada ativo é a parte dele na carteira, e o ganho diz "na bolsa". |
| "Ao ano" aparece com menos de 365 dias, e "do CDI" aparece com carteira negativa. | DA | baixa | P | Esconder nesses casos. |

### Uso e textos (usuário final, UX)

| Achado | Quem | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- | --- |
| O texto de privacidade diz "no seu computador" (`auth-screen.tsx:139,216`, `account-view.tsx:363`). O app vai rodar pelo Cloudflare Tunnel. | U | alta | P | Feito (dono, 2026-12-15): "Seus dados ficam no servidor da sua família e não são vendidos nem compartilhados". |
| No celular, a Visão geral põe o Hero baixo, "Próximos 7 dias" tarde e Proventos depois de Oportunidades. | UX | alta | M | Reordenar no celular: Hero, 7 dias, proventos, oportunidades. |
| Em Finanças, as abas Contas e Importar ficam por último, e "Saldo inicial" e "Saldo do dia" confundem. | U | média | P | Feito: Contas e Importar extrato logo depois do Resumo e rótulos com exemplo. |
| Os textos de cartões, terceiros e transferência são técnicos. | U | média | M | Revisão com `design:ux-copy`. |
| Não dá para ignorar uma linha importada nem restaurar o que foi excluído (ver DE-6). | U, DE | média | M | **Feito** (trazer de volta): ao reenviar o arquivo, o app diz quantas linhas dele foram excluídas e oferece "Trazer de volta". Guardamos só a chave da linha, sem valores, então não há lista com os dados. Para ignorar uma linha, basta excluí-la depois de importar. |
| Os quatro tipos de meta confundem, e o número mágico não tem exemplo. | U | média | M | Feito: "Qual meta usar?" em Patrimônio e Metas. |
| A Família não vê Finanças. | U | média | G | Feito (dono, 2026-12-15: pode ver): só totais, com permissão própria (ADR 0026). |
| A primeira entrada não pergunta qual tela abrir. | U | média | M | Feito: cartão "Tela inicial" na primeira entrada e em Conta. |
| O aviso de cadastro fechado só aparece no fim, e falta "esqueci a senha" na tela de entrada. | U | média | P | Feito: aviso antes do formulário; "Esqueci a senha" já explicava a redefinição. |
| Há cartões fora do padrão `Card` e controles feitos à mão. | UX | média | M | **Feito:** cartões, botões e ações de linha vêm de `components/ui.ts`, com um teste que barra cópia à mão. |
| Os esqueletos não têm `role`, e os estados vazios não têm ação. | UX | média | M | `role="status"` e uma ação em cada vazio. Esqueletos: feito (`Pulse` em `components/card.tsx`); falta a ação nos vazios. |
| O texto verde de 12 px tem contraste perto de 4,0–4,4. Dados principais aparecem em 12 px, e as colunas têm 18 px no celular. | UX | baixa | P | Ajustar o token e o tamanho mínimo. |
| Plurais, "Negociação" × "Movimentação" e subtítulos longos. | UX | baixa | P | Glossário de UI. |
| O resumo do assessor cita o Claude Code. | U | baixa | P | Texto neutro. |

### Testes (QA)

| Achado | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- |
| `averageNewMoney` falha com buraco no histórico e com dia 31. | média | P | Testes de borda. |
| `goalArrival` não é testado nos limites 600/601 meses, com valor negativo e na virada do ano. | média | P | Testes de borda. |
| `groupAgenda` não é testado na virada do ano, em 31/12, sem dados e com estimados (estimados ganharam teste no #302). | média | P | Completar os testes. |
| `lastBuy` em empate e `created_at` em texto. | média | P | Testes. |
| `todayIso` e `currentMonth` não são testados com fuso. | média | P | Teste com `TZ` fixo. |
| A repetição de compra não é testada em USD nem com 10 casas. As frases de proventos e da Visão geral têm poucos casos. | baixa | P | Testes. |
| As rotas income-check e market não têm teste de 404. | baixa | P | Teste de isolamento. |
| Extrair `arrivalText` de `ArrivalLine` para testar o texto. | baixa | M | Refatorar com teste. |

### Dados e desempenho (engenheiro de dados)

O veredito do engenheiro de dados é que o modelo é sólido: FKs compostas por carteira, `_owned()` em todo repositório, dedupe com `ON CONFLICT` e backup bem feito. Ele não achou vazamento entre pessoas nem N+1 grave. Os riscos são de disponibilidade e algumas lacunas de integridade.

| # | Achado | Grav. | Esf. | Próximo passo |
| --- | --- | --- | --- | --- |
| DE-1 | `get_db` segura a conexão durante a espera do Yahoo (até 8 s por lote). O pool usa o padrão do SQLAlchemy, e as travas por rota somadas passam do pool. | média | M | Ler, soltar a conexão, buscar e gravar numa sessão curta. Definir o pool e `idle_in_transaction_session_timeout`, e pôr um semáforo global. |
| DE-2 | A mesma tela recalcula ledger, proventos e preços em cada rota (3 a 6 leituras por abertura). | média | M | **Não será feito** (medido em 2026-12-16): com 300 lançamentos e 300 proventos, a rota mais lenta leva 0,26 s; com 3.000 de cada, 0,6 s; com 10.000 e 6.000, 1,4 s (API e banco locais, cotações desligadas). O ganho não paga o risco de mostrar número velho. |
| DE-3 | `closes_between` lê o intervalo diário inteiro para usar poucos pontos (contributions com ano, issues). | média | P | Usar `last_closes_at` quando os pontos forem poucos. |
| DE-4 | O cache global de preços é gravado na transação da pessoa e pode travar outra pessoa no `ON CONFLICT`. A primeira carga busca desde 2000. | média | M | Sessão própria com commit por ativo e um comando para aquecer o cache. |
| DE-5 | Uma resposta vazia do Yahoo (ativo deslistado) não marca cobertura e é buscada de novo a cada pedido. | média | P | Cache negativo de 1 dia. |
| DE-6 | Desfazer uma importação não limpa `import_exclusions`. Ao reimportar, as linhas excluídas antes são puladas sem aviso e contadas como "duplicadas". | média | M | Gravar `import_id` na exclusão e limpar ao desfazer, ou avisar a contagem em `notes`. |
| DE-7 | `trades.import_id` é a única FK de importação sem índice. | baixa | P | Migração com `Index(portfolio_id, import_id)`. |
| DE-8 | A importação do ledger grava o nome do arquivo sem máscara. Finanças e notas usam `safe_file_name`. | baixa | P | Máscara estreita (CPF, 8+ dígitos) também no ledger. |
| DE-9 | `trades.currency` não tem `CHECK` de moeda, e as outras tabelas têm. | baixa | P | `CHECK … NOT VALID` e depois `VALIDATE`. |
| DE-10 | Toda importação carrega o ledger inteiro para casar duplicatas entre fontes. | baixa | M | Filtrar por ativos e janela de datas do arquivo. |
| DE-11 | `GET /income` e `/income/analysis` carregam tudo, sem paginação nem trava. | baixa | M | `GROUP BY` no banco, paginação e trava. |
| DE-12 | `update_auto` faz um UPDATE por linha, e `get_holding` carrega todos os investimentos. | baixa | P | UPDATE em lote e busca por id. |
| DE-13 | O backup guarda na memória o dump inteiro, com o cache de preços. | baixa | P | `--exclude-table-data` do cache e poda no `admin cleanup`. |
| DE-14 | Um arquivo truncado (mais de 50 mil linhas) grava o SHA, e reenviar diz "já importado". | baixa | P | Não registrar o hash quando houver truncamento. |
| DE-15 | A numeração das migrações pula a 0042. | baixa | P | Nota no README das migrações. |

## 4. Ideias

- Token de versão do ledger para invalidar caches (DE).
- Teste de desempenho com 50 mil negociações e 1.000 proventos sintéticos, com `EXPLAIN` (DE).
- Carteira de demonstração por CSV + `POST /imports`, testando a importação em dobro (DE, sobre o #301).
- Patrimônio mês a mês a mercado, além do custo (DE, liga ao achado 2 do top 10).
- Exportação LGPD com os comprovantes de Finanças num zip (DE).

## 5. Ordem sugerida

1. **Pequenos de alta:** 7 (DARF), 9 (simulador) e 5 (convite único, que fecha a lacuna de privacidade).
2. **Números coerentes:** 4 (ritmo), 1 e 3 (uma fonte para "o que comprar" e para os pesos), as janelas de 12 meses fechados e depois o 2 (nomes).
3. **Antes da família:** DE-1, DE-4, DE-5, DE-6 e o top 10 item 10 (e2e de isolamento).
4. **Uso:** 6, 8, ordem no celular, glossário de métricas.
5. **Decisões do dono:** texto "no seu computador" e Família com Finanças (registrar em `2026-12-07-pendencias.md`).

## 6. Situação em 2026-12-16

Cada linha sem "Feito" acima foi conferida no código. As tabelas das seções 2 e 3 ficam como foram escritas; vale o que está aqui.

| Item | Situação |
| --- | --- |
| Top 10: 1, 4, 5, 7, 8, 9 e 10 | Feito. |
| Top 10: 2 (nomes) | Feito. "Valorização do ano" não existe mais. "Patrimônio no fim do mês, pelo custo" fica: o número inclui contas e cartões, então "Investido" estaria errado. |
| Top 10: 3 (pesos) | Feito. O peso na bolsa e o peso na carteira inteira aparecem lado a lado, e a distribuição passou a usar o valor de mercado, com o custo no lugar quando falta cotação (`positionValue` em `lib/weights.ts`). O total dela é o patrimônio investido da Visão geral. |
| Top 10: 6 (venda sem compra) | Feito: botão em cada linha com erro e ajuda da B3 na tela Importar. |
| Produto: janelas de 12 meses fechados (proventos e gasto médio), YoC, categoria neutra, reserva com liquidez, histórico curto, "ao ano" e "do CDI" | Feito. |
| Uso: ordem da Visão geral no celular, ação nos estados vazios | Feito. |
| Testes: bordas de ritmo, meta, agenda, última compra, fuso e repetição; 404 na conferência de proventos; `arrivalText` | Feito. `market` não guarda nada por pessoa, então não há recurso alheio para testar. |
| DE-3 a DE-9, DE-12, DE-13 e DE-15 | Feito. |
| DE-1 | Feito em parte. O pool cobre todas as travas com folga, e o banco encerra transação parada. Algumas rotas ainda seguram a conexão enquanto esperam o Yahoo (segundos). Rever só se a família esbarrar em "tente de novo". |
| DE-10 | **Não será feito** (medido em 2026-12-16): importar 200 linhas leva 0,3 s numa carteira vazia e 0,7 s numa com mais de 5.000 lançamentos. |
| DE-11 | **Não será feito** (medido em 2026-12-16, em carteira com 3.000 lançamentos): com 10.000 proventos, `GET /income` leva 0,8 s (3 MB) e `/income/analysis`, 0,3 s; com 3.000, 0,35 s e 0,2 s. |
| DE-14 | Feito de outro jeito. Reenviar o mesmo arquivo leria as mesmas 50 mil linhas, então largar o hash não traria o resto. A mensagem agora manda baixar em períodos menores e enviar cada arquivo. |

Faltam só acertos de texto e tamanho, sem efeito em número: textos de cartões, terceiros e transferência em Finanças, letra de 12 px em dados principais e plurais.

**Em 2026-12-17 (fecha a revisão):**
- Contraste: medido em todos os temas, o texto verde, o vermelho e o "muted" ficam entre 4,99:1 e 10:1 (o mínimo AA é 4,5:1). Nada a mudar.
- 12 px: o total do ano no mapa de proventos subiu para 14 px; os meses continuam compactos.
- Plurais: os números com palavra fixa ("1 arquivos", "cerca de 1 meses", "nos próximos 1 meses") passam por `lib/plural.ts`. "Negociação" e "Movimentação" são os nomes dos dois relatórios da B3 e ficam.
- Finanças: os textos de terceiros e transferência já estavam em linguagem comum; a aba Cartões perdeu "ligado ao cartão" e "estorno".

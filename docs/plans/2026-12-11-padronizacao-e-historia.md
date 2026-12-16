# Padronização visual, menu e uma história por tela (2026-12-11)

Origem:

- Três revisões sobre a `main` 1.54.0: UX/UI das telas de investimento, UX/UI do dia a dia e arquitetura de informação.
- Um tour no navegador pelas 19 telas, em 1366 e 390 px, com uma pessoa sintética que tem 10 ativos, 14 meses de proventos, uma venda, renda fixa, reserva e Finanças.

O dono delegou as decisões ("faça da forma que você achar melhor") e pediu:

- padronização visual;
- telas mais objetivas;
- uma história que faça sentido em cada página;
- testes de usabilidade e de funcionalidade;
- sugestões do que tornaria a ferramenta mais automática e fácil, olhando o mercado (Investidor10, Status Invest, Gorila, Kinvo e outros).

## 1. O que o tour e as revisões acharam

O tour de referência deu 76 de 76 OK: axe sem violações, sem rolagem lateral nas 19 telas e nas duas larguras, e sem erros no console. Os problemas são de **forma e de história**, não de quebra:

| # | Achado | Onde | Gravidade |
| --- | --- | --- | --- |
| 1 | Legenda da barra do patrimônio líquido se sobrepõe ("R$ 63.61■,40" com "Reserva" por cima) | Visão geral, 1366 px | alta |
| 2 | "Avisos da carteira" recolhido parece um cartão em branco: não diz quantos avisos há dentro | Visão geral | média |
| 3 | "Próximos 7 dias" vira um cartão alto e quase vazio ao lado de três blocos empilhados | Visão geral | média |
| 4 | A Análise tem 13 seções numa rolagem só (cerca de 5300 px); o cadastro dos ativos é uma tabela de manutenção no meio da análise | Análise | alta |
| 5 | O patrimônio aparece em 5 blocos da home, com dois totais diferentes (líquido × estimado) que o próprio app precisa explicar | Visão geral | alta |
| 6 | "Oportunidades" só ordena, não filtra: chega a mostrar ativo "acima do preço médio" | Visão geral, Análise | alta |
| 7 | Dois estilos de cartão: o padrão, sem borda e com `p-5 sm:p-6`, e o de Finanças, com `border` e `p-4`; 9 constantes `CARD` locais | todas | média |
| 8 | Botões com 3 a 5 tamanhos (lado a lado com alturas diferentes); campos com 4 raios | todas | média |
| 9 | Cerca de 30 alvos de toque menores que 44 px; 6 campos com fonte menor que 16 px no celular (o iOS dá zoom) | todas | alta no celular |
| 10 | O mesmo papel de número em `text-lg`, `text-xl` e `text-2xl`; gaps de 4, 5, 6 e 8 na mesma página | todas | média |
| 11 | Menu com 17 itens e 3 grupos (cerca de 1130 px): rola num monitor 1080p | lateral | alta |
| 12 | Sem cotações, "Resultado" e "Oportunidades" mostram só "ligue as cotações"; a pessoa não sabe o que perde | Posições, Análise, home | média |

## 2. Decisões tomadas (delegadas pelo dono)

| Pergunta | Decisão | Por quê |
| --- | --- | --- |
| Quem só usa Finanças | Abre direto em `/financas` | A home passa a ser só de investimentos; mostrar "você não tem investimentos" a quem só controla gastos é ruído |
| Patrimônio líquido, taxa de poupança e objetivos | Página nova **Patrimônio** (absorve `/objetivos`), no grupo do dia a dia | Finanças já tem 8 abas; patrimônio é a soma de tudo, não um gasto |
| Reserva na home | Uma linha na faixa de risco ("Reserva cobre 5 meses") | É proteção, não investimento; basta saber se está ok |
| Critério de oportunidade | Abaixo do preço médio **ou** do teto, mostrando as duas distâncias, o peso na carteira e um aviso quando passa do limite de concentração | Evita incentivar "baixar o médio" num ativo que só cai ou que já pesa demais |
| Série "Carteira" da rentabilidade | Renomear para **Bolsa** | É o que ela mede; a renda fixa tem o próprio comparativo com o CDI |

## 3. A história de cada tela

Cada tela responde a uma pergunta, nesta ordem: **quanto → como mudou → onde está → o que rende → o que fazer**.

| Tela | Pergunta | Ordem dos blocos |
| --- | --- | --- |
| **Visão geral** | "Como estão meus investimentos?" | 1. DARF vencido (se houver). 2. Patrimônio investido, com o ganho ou perda de hoje, do mês, do ano e desde o início, em R$ e %, e o CDI ao lado. 3. Desempenho por mês (12 barras de %) e por ano. 4. Proventos: recebido no mês, a receber e média de 12 meses. 5. Onde está o dinheiro (classes × meta). 6. Oportunidades (abaixo do PM/teto) ao lado de Hoje no mercado. 7. Comprar para rebalancear. 8. Próximos 7 dias (só investimentos). 9. Faixa de risco: maior ativo × limite, % em dólar, reserva. 10. Pendências recolhidas |
| **Posições** | "O que eu tenho e como cada um está?" | Totais → filtros → tabela (com selo de inconsistência) → alocação × meta → vendas. Aba **Metas** (quantidade/valor e número mágico) |
| **Proventos** | "Quanto rende e está crescendo?" | Mês e 12 meses → gráfico com média móvel → por ativo e por classe → agenda → aba **Aluguel** |
| **Renda fixa e reserva** | "Meu dinheiro seguro está bem guardado?" | Reserva × meta → títulos por vencimento → contra o CDI → FGC |
| **Análise** | "Por que está assim e o que mudar?" | Abas: **Desempenho** (evolução, rentabilidade, de onde veio o ganho), **Oportunidades** (preço × PM × teto, rebalancear, acompanhar), **Risco** (concentração, dólar, distribuição), **Simulador**. O cadastro dos ativos vai para Posições → Cadastro |
| **Compras e vendas** | "O que eu lancei?" | Extrato com filtros → eventos com custo a informar → aba **Importar** |
| **Imposto** | "Devo algo?" | Mês atual (termômetro dos R$ 20 mil) → DARFs → ano |
| **Finanças** | "Para onde foi meu dinheiro?" | Igual hoje, no mesmo padrão de cartão |
| **Patrimônio** | "Estou ficando mais rico?" | Patrimônio líquido → mês a mês → taxa de poupança → objetivos → metas de patrimônio e renda passiva |
| **Fechamento do mês** | "Como foi o mês?" | Igual hoje |

## 4. Padrão visual único

As peças ficam em `components/ui.ts`, com `<Card>`, `<CardHeader>`, `<Skeleton>` e `<EmptyState>`.

| Peça | Regra |
| --- | --- |
| Cartão | `bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6`, sem borda nem sombra |
| Cabeçalho | h2 `font-display text-lg font-semibold`, sem ícone; ação "Ver X" no topo à direita, `min-h-11` |
| Seção fora de cartão | `font-display text-xl` |
| Espaços | `gap-6` entre seções e colunas, `gap-3` entre tiles, `gap-4` dentro do cartão, linha de lista `py-3` |
| Grade | 12 colunas: 8/4, 7/5 ou 6/6; cartões lado a lado com `h-full`; 4 KPIs só a partir de `xl` |
| Números | N1 `font-display text-3xl` (um por cartão), N2 `font-display text-2xl font-semibold` (tile), N3 `text-lg font-semibold` (linha); rótulo `text-muted text-sm` |
| Botões | `btnPrimary`, `btnSecondary`, `btnDanger`, `btnLink`, `rowAction`: altura única e `min-h-11` no celular |
| Campo | `rounded-xl`, `text-base sm:text-sm`; a largura fica com o formulário |
| Gráfico | `h-56` padrão, `h-64` o principal da página, `h-40` compacto |
| Estados | esqueleto com o grid da tela e `role=status`; vazio com ação; erro com botão `min-h-11` |

## 5. Menu: lateral com 3 grupos e 11 itens

| Grupo | Itens |
| --- | --- |
| — | Visão geral |
| Investimentos | Posições (aba Metas ← `/metas`) · Proventos (aba Aluguel ← `/aluguel`) · Renda fixa e reserva (← `/reserva`) · Análise · Compras e vendas (aba Importar ← `/importar`) · Imposto de renda |
| Dia a dia | Finanças · Patrimônio (← `/objetivos`) · Agenda · Fechamento do mês |
| Rodapé (avatar) | Conta e privacidade · Carteiras e família · Tema · Sair |

- Uma única lista (`components/nav-items.ts`, com as regras puras em `lib/navigation.ts`) alimenta a lateral, o "Mais", o título do cabeçalho e o Ctrl+K.
- As telas filhas aparecem como abas no topo da tela-mãe (`SectionTabs`). Até o PR 8, "Objetivos" segue com esse nome.
- As URLs antigas continuam valendo, porque há links internos para elas.
- A barra do celular continua igual.

## 6. Entregas, em ordem

| # | PR | Escopo |
| --- | --- | --- |
| 1 | `refactor(web): shared ui primitives` | `ui.ts`, `<Card>`, `<CardHeader>`, `<Skeleton>`, `<EmptyState>`; corrige os achados 1 e 2 |
| 2 | `fix(web): touch targets and mobile inputs` | Achado 9 |
| 3 | `refactor(web): investment screens on the standard` | Visão geral, Posições, Análise, Proventos, Renda fixa, Reserva, Metas, Aluguel, Imposto |
| 4 | `refactor(web): finance and daily screens on the standard` | Fim do estilo de Finanças; botões, campos e ações de linha únicos |
| 5 | `feat(web): grouped navigation` | Menu de 11 itens, abas que absorvem páginas, redirects |
| 6 | `feat(api): period gain in BRL` | Ganho em R$ por mês e por ano (posições abertas + vendas + proventos), com TDD e teste de isolamento. Em `GET /portfolio/returns`: `gain`/`income` em meses e anos e `period_gain` |
| 7 | `feat(web): investment-only overview` | A história da seção 3 para a home; oportunidades filtradas. Primeira parte: "Quanto a bolsa rendeu" (mês, ano e desde o início em R$ e %, com o CDI) e oportunidades filtradas com peso e limite. Os cartões de Finanças saem da home junto com o PR 8 (Patrimônio), para nada sumir antes |
| 8 | `feat(web): net worth page` | Página Patrimônio (`/patrimonio`, aba Objetivos): patrimônio líquido, taxa de poupança, metas de patrimônio e renda passiva e o mês a mês saem da Visão geral, junto com "Este mês" de Finanças; quem só usa Finanças abre em `/financas`. A reserva segue como cartão na home (a faixa de risco fica para depois) |
| 9 | `feat(web): analysis tabs` | Análise em abas; cadastro dos ativos vai para Posições. Abas como páginas: Desempenho (`/analise`: resumo, evolução, rentabilidade, composição, rankings), Oportunidades (`/analise/oportunidades`: preço × PM × teto, rebalancear, acompanhar), Risco (`/analise/risco`: concentração, dólar, onde está o dinheiro, distribuição) e Simulador (`/analise/simulador`); moeda e classe valem entre as abas. O cadastro vira a aba `/cadastro` de Posições |

Cada PR passa por lint, typecheck, vitest, build e check_docs, e pelo tour no navegador (`tour.py`, 1366 e 390 px, com axe e prints antes e depois).

## 7. Sugestões para ficar mais automático e fácil

O que os concorrentes fazem e o projeto ainda não faz, em ordem de valor para o dia a dia. A lista viva de ideias anteriores está em `2026-12-05-ideas-and-competitors.md`.

| # | Sugestão | Por quê | Referência no mercado |
| --- | --- | --- | --- |
| 1 | **Central de inconsistências** em Posições:<br>• custo a informar<br>• custo zero (troca de ticker como TRPL4 → ISAE4)<br>• preço fora da curva do dia<br>• venda maior que a posição<br>• quantidade diferente da B3<br><br>Cada uma com a correção num clique | O número só vale se a base estiver certa; hoje a pessoa descobre o erro por acaso | Gorila e Kinvo conferem com a B3; reclamações de loja mostram que duplicidade é a maior dor |
| 2 | **Conferência com a posição da B3** (Excel de Posição) | Fecha o item 1 com a fonte oficial | Gorila, Kinvo |
| 3 | **Cotações ligadas por padrão depois da primeira vez**, com aviso claro do que sai (só os códigos) | Sem cotação, metade das telas mostra "ligue as cotações" | Todos mostram valor de mercado direto |
| 4 | **Alerta de preço**: ativo cruzou o teto ou caiu X% abaixo do preço médio, como selo no menu (push depois, M6) | É a "oportunidade" chegando até a pessoa, sem precisar abrir a tela | Investidor10 (alertas), Status Invest |
| 5 | **Lançar mais rápido**:<br>• "repetir última compra"<br>• colar a linha da nota<br>• quantidade sugerida pelo plano de aporte<br>• atalho "Registrar aporte do mês" | Lançar é a tarefa mais repetida | Kinvo e Gorila (importação), Mobills (repetir lançamento) |
| 6 | **Rentabilidade em R$ e % por mês e ano, com IBOV, IFIX e CDI** | É a primeira pergunta de quem investe | Gorila, Kinvo, Investidor10 |
| 7 | **Proventos: projeção dos próximos 12 meses e yield on cost por ativo** | Mostra se a "renda passiva" está crescendo e o que cada ativo paga sobre o que custou | Investidor10 (projeção), Status Invest (agenda) |
| 8 | **Primeiros passos para a família**: checklist de 4 itens (importar B3, conferir, definir metas, ligar cotações) | Quem não é técnico precisa de um caminho | Organizze, Mobills (onboarding guiado) |
| 9 | **Resumo semanal** em uma tela ou e-mail local: ganho, proventos, oportunidades e pendências | Hábito sem precisar lembrar de abrir | Monarch, Sharesight |
| 10 | **Indicadores do ativo** (DY, P/VP, P/L) ao lado do teto | Ajuda a decidir o teto | Status Invest, Investidor10; depende de fonte pública confiável e gratuita, ainda a escolher |

Os itens 1, 3, 5 e 6 dependem só de código e entram logo depois das entregas da seção 6. Os itens 2 e 10 dependem de um arquivo de exemplo ou de uma fonte de dados, e vão para `2026-12-07-pendencias.md`.

## 8. Tudo o que falta, numa lista só (2026-12-11)

Esta seção junta, sem repetição, o que segue aberto de:

- as seções 6 e 7 deste plano;
- a revisão de 2026-12-10 (`2026-12-10-revisao-geral.md`, com os papéis de dados e de usuário final);
- os pedidos do dono ainda não feitos.

Feito desde a revisão de 10/12 (só para referência):

| Item | PR |
| --- | --- |
| Meta de renda passiva | #220 |
| "Só bolsa" no texto | #220 |
| DARF explicado | #220 |
| Barra do celular | #220 |
| "Para terceiros" fora dos gastos | #221, #229 |
| CAGR e % do CDI | #222 |
| Variação neutra no patrimônio | #224 |
| Proventos com números primeiro | #225 |
| Índice da Análise | #234 |
| Totais em Posições | #231 |
| Menu agrupado | #236 |
| Glossário com "?" | #241 |
| Topo da Visão geral | #243 |
| Média móvel dos proventos | #246 |
| Peças visuais | #249 |
| Toque de 44 px | #250 |

Ordem: **P1** muda decisão ou confiança no número; **P2** deixa mais fácil e mais claro; **P3** é complemento.

### 8.1 Estrutura e visual (UX)

| P | O que | Por quê |
| --- | --- | --- |
| P1 | Telas de investimento no padrão (`Card`, `CardHeader`, números em 3 níveis, gaps, `h-full`, alturas de gráfico) — entrega 3 | Leitura igual em todas as telas; hoje cada uma tem seu tamanho |
| P1 | Finanças e dia a dia no padrão, botões e ações de linha únicos — entrega 4 | Fim do segundo estilo de cartão; botões lado a lado com a mesma altura |
| P1 | Menu de 11 itens sem rolagem, uma lista para lateral, "Mais" e Ctrl+K — entrega 5 | Achar as coisas sem rolar; menos telas soltas |
| P2 | Análise em abas (Desempenho, Oportunidades, Risco, Simulador); cadastro dos ativos vai para Posições — entrega 9 | Hoje é uma rolagem de 5300 px |
| P2 | Estados iguais em todas as telas: esqueleto com o formato do bloco, vazio com ação, erro com "Tentar de novo" | A pessoa sempre sabe o que fazer |
| P2 | ~~Ocultar valores também esconde proporções em barras e no gráfico de proventos~~ (feito) | Hoje dá para deduzir valores pelas barras |
| P3 | Nome do ativo ao lado do código (ITSA4 → Itaúsa) (**Feito em 2026-12-16**, com cotações ligadas) | Quem não decora código entende a lista |

### 8.2 A história do relatório (storytelling)

| P | O que | Por quê |
| --- | --- | --- |
| P1 | Visão geral só de investimentos na ordem quanto → como mudou → onde está → o que rende → o que fazer — entrega 7 | Em 10 segundos a pessoa sabe como está |
| P1 | Página **Patrimônio**: patrimônio líquido, mês a mês, taxa de poupança, objetivos e metas de patrimônio e renda — entrega 8 | Tira de três telas o que é "estou ficando mais rico?" |
| P1 | ~~Um "patrimônio" só por tela, com nome que diz a base: "Investido hoje" (mercado) e "Tudo o que tenho menos o que devo" (líquido)~~ **feito:** a Visão geral, a ponte do mês a mês e a família dizem "Investido hoje"; "Patrimônio líquido" só em /patrimonio | Hoje o estimado e o líquido aparecem lado a lado com números diferentes |
| P2 | Frase-resumo no topo de cada tela, gerada dos números ("Sua carteira subiu 1,8% no mês, acima do CDI; recebeu R$ 146 de proventos; 2 ativos abaixo do teto") **Visão geral feita** (`overview-story.ts`); **Proventos feita** (`income-story.ts`); **Finanças, Patrimônio, Renda fixa e Imposto feitas em 2026-12-16** (`screen-stories.ts`); Posições já abre com os totais | Conta a história antes dos gráficos |
| P2 | ~~Fechamento do mês com patrimônio, rentabilidade do mês e "% sem categoria"; atalho na Visão geral nos 10 primeiros dias~~ **feito** (`month-performance.tsx`, `MonthCloseReminder`) | O ritual do mês fica completo |
| P2 | ~~Relatório anual do investidor: patrimônio em 31/12, rentabilidade, aportes, proventos, IR, alocação (PDF como o Fechamento)~~ **feito** em `/relatorio-anual` (sem a alocação: a de 31/12 não é guardada; a de hoje está em Análise) | Retrato do ano para guardar e comparar |
| P3 | ~~Retrato em data passada (hoje × 31/12 × 12 meses atrás)~~ **feito:** "Como a carteira mudou" na Análise (`GET /portfolio/snapshot`), só a bolsa | Ver como a carteira mudou de forma |

### 8.3 Análise de dados (números certos e comparáveis)

| P | O que | Por quê |
| --- | --- | --- |
| P1 | Ganho em R$ por mês e por ano (posições + vendas + proventos) na API — entrega 6 | "Quanto ganhei" em dinheiro; derivar no navegador transforma venda com lucro em "queda" |
| P1 | ~~"Dinheiro novo" com uma definição só (compras − vendas), separado de "valorizou"~~ **feito:** `money_in` no domínio, `contributed` na série de valor e "Dinheiro novo no período" na evolução | Hoje "aporte" tem duas contas diferentes |
| P1 | ~~Rentabilidade com renda fixa: série "Bolsa" (renomeada) e outra da carteira inteira com a renda fixa pelo rendimento~~ **feito:** "Bolsa" / "Bolsa + renda fixa" (`fixed_income=true`, ADR 0015) | "Carteira" hoje é só bolsa |
| P2 | ~~Patrimônio a mercado mês a mês, por vários anos, e tabela por ano (inicial + aportes + rendimento = final)~~ **feito:** o gráfico de evolução já ia a 5 anos e tudo; a tabela "Ano a ano" fica abaixo dele na Análise (`year-by-year.ts`) | Crescimento real, não pelo custo |
| P2 | ~~De onde veio o resultado: retorno e contribuição por classe e por ativo~~ **feito:** contribuição em reais por classe e por ativo (`GET /portfolio/contributions`, card na Análise); o retorno % por classe fica para depois | Saber o que puxou para cima ou para baixo |
| P2 | Médias com a mesma janela (12 meses fechados) em todas as telas | Hoje há 3, 5, 11 e 12 meses e 365 dias |
| P2 | ~~Risco simples: queda atual contra o pico, pior 12 meses, tempo de recuperação~~ **feito:** "Quedas da bolsa" na aba Risco (`risk-card.tsx`, `lib/risk.ts`) | Saber o tamanho do susto possível |
| P2 | ~~Proventos: DY da carteira, yield on cost por ativo, ano contra ano, por classe em 24 meses, projeção dos próximos 12 meses~~ **feito:** DY da carteira no destaque de 12 meses e "Contra o ano anterior" no histórico por ano (`income-yield.ts`); yield on cost, projeção de 12 meses e classe por período já existiam | Ver se a renda passiva cresce e de onde vem |
| P2 | ~~Proventos: filtro por segmento (papel/tijolo) e "Dividir por" empilhado com valor e % (pedido do dono, "PR B")~~ **feito:** filtro "Setor" (nos FIIs, o tipo do fundo) e "Dividir por" classe, tipo ou setor (`income-split.ts`, `split` em `GET /income/analysis`) | Comparar tipos de FII e classes no mesmo gráfico |
| P3 | Comparar com IBOV, IFIX e IPCA por ano (**Feito em 2026-12-16**, sem o IFIX, que segue sem fonte pública) | Índice certo para cada classe (IFIX depende de série pública) |
| P3 | Vendas com subtotal por ano e por ativo; custos de negociação somados (**Feito em 2026-12-16**) | Quanto o giro custa |

### 8.4 Inconsistências e confiança

| P | O que | Por quê |
| --- | --- | --- |
| P1 | **Central de inconsistências** em Posições:<br>• selo e lista no topo;<br>• modal com todas as transações do ativo, a com problema primeiro e o motivo;<br>• correção ali mesmo.<br><br>Casos: custo a informar, custo zero (troca de ticker como TRPL4 → ISAE4), preço fora da curva do dia, venda maior que a posição. **Feito** (`GET /portfolio/issues` + `IssuesCard`); venda maior que a posição já é recusada ao gravar. Troca de código sugerida pela mesma central (item seguinte). | Número errado na base contamina tudo |
| P1 | Vincular ticker antigo ao novo (sugestão automática quando um some e outro aparece com a mesma quantidade) | Resolve custo zero de troca de código |
| P2 | Conferência com o Excel de Posição da B3 (depende de um arquivo de exemplo anonimizado) | Fonte oficial para a quantidade |
| P2 | Aviso quando a cotação, o saldo da renda fixa ou o CDI estão velhos, com a data | Saber se o número é de hoje |

### 8.5 Mais automático e mais fácil (usuário)

| P | O que | Por quê |
| --- | --- | --- |
| P1 | Cotações ligadas depois da primeira vez, com o aviso do que sai (só os códigos) | Sem cotação, metade das telas mostra "ligue as cotações" |
| P1 | Oportunidades filtradas: abaixo do PM ou do teto, com peso e alerta de concentração, e quantos ativos estão sem teto | Hoje mostra até ativo acima do PM |
| P2 | ~~Alerta de preço como selo no menu (cruzou o teto, caiu X% abaixo do PM)~~ **feito:** selo em "Análise" com os ativos no preço teto ou abaixo dele (`PriceAlertBadge`); o "X% abaixo do PM" espera o dono escolher o X; push depois (M6) | A oportunidade vem até a pessoa |
| P2 | Lançar mais rápido: ~~"repetir última compra"~~ **feito** ("Repetir" em cada linha e "Repetir última compra" em Compras e vendas), ~~quantidade sugerida pelo plano de aporte~~ **feito** ("Lançar" em cada ativo do plano, em Posições e em Metas, abre a compra preenchida), ~~"Registrar aporte do mês"~~ **feito** (atalho na Visão geral que abre o plano de aporte) | Lançar é a tarefa mais repetida |
| P2 | Simulador e metas com o ritmo real ("no ritmo atual, chega em MM/AAAA"), preenchidos com aporte médio, retorno realizado e IPCA (feito em parte: aporte médio no simulador e data da meta de patrimônio; retorno realizado e IPCA ainda não) | Meta sem prazo realista desanima |
| P2 | ~~Aporte mensal planejado × feito, guardado~~ **feito:** cartão em Metas por ativo (bolsa e renda fixa, por moeda; o plano vale do mês em que foi definido em diante) | Saber se cumpriu o combinado |
| P2 | ~~Primeiros passos para a família (importar B3, conferir, metas, cotações)~~ (feito) | Quem não é técnico precisa de um caminho |
| P2 | ~~Agenda agrupada (hoje, semana, mês) com subtotais~~ (feito) | Ver o que vem pela frente sem somar de cabeça |
| P2 | Cartão "Quem vê o quê" em Conta (administrador, o que sai do app, backups) — texto decidido pelo dono | Confiança para a família usar |
| P3 | Níveis do número mágico (XP: 1, 2, 5, 10, 15, 20, 25, 100) — escada a confirmar | Meta por ativo que dá vontade de cumprir |
| P3 | "E se eu vender?" com o IR estimado | Decidir venda sabendo o imposto |
| P3 | ~~Resumo semanal numa tela~~ **feito** em `/resumo` | Hábito sem precisar lembrar |
| P3 | Indicadores do ativo (DY, P/VP, P/L) ao lado do teto | Ajuda a decidir o teto; depende de fonte pública |

### 8.6 Em andamento ou dependente do dono

- Prejuízo de abertura no day trade: branch `feat/day-trade-opening-loss`, com trabalho local.
- M1 a M9 em `2026-12-07-pendencias.md`: acesso fora de casa, push, Open Finance, exterior no IR e outros.

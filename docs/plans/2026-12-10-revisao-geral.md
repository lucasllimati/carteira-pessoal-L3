# Revisão geral para deixar o app completo (2026-12-10)

Pedido do dono: o que falta para o app ficar "super completo" em funcionalidades, gráficos, dados, carteira, gastos e visão geral dos investimentos (retrato da carteira, crescimento, proventos e rendimentos).
Estado revisado: `main` até o PR #212 (passkeys no #213; prejuízo inicial de day trade e PWA em andamento).
Revisores: `consultor-investimentos` (I), `data-analyst` (D), `ux-ui-reviewer` (U) e `usuario-final` (F). Os achados de gravidade alta foram conferidos no código. Não entra o que depende do dono (M1–M9 em [2026-12-07-pendencias.md](2026-12-07-pendencias.md)).

Esforço: P = até meio dia, M = um ou dois PRs, G = vários PRs ou mudança de definição.

## Top 10 (ordem de ataque)

| #   | Achado                                                                                                                                                                   | Quem    | Grav. | Esf. | Próximo passo                                                                                                                                                                                                       |
| --- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------- | ----- | ---- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 1   | Meta de renda passiva: "R$ X por mês nos próximos N meses" é aumento de renda e parece aporte (conferido em `lib/goals.ts:23` e `goals-card.tsx:97`)                     | I       | Alta  | P    | Converter a renda alvo em patrimônio necessário e aporte por mês (reusar `targetForIncome` do simulador)                                                                                                            |
| 2   | Rentabilidade e Evolução são só da bolsa, mas dizem "carteira" (conferido em `application/value_history.py:21`)                                                          | D       | Alta  | P    | Rótulo "Só bolsa"; depois, linha de renda fixa com `monthly_yield`                                                                                                                                                  |
| 3   | DARF e Sicalc sem explicação nem link; "Código" sem explicação (conferido em `imposto/monthly-tax.tsx:192` e `darf-attention.tsx:125`)                                   | F       | Alta  | P    | Duas frases do que é a guia e "como pagar" em 3 passos com o link oficial, com fonte                                                                                                                                |
| 4   | Gastos do mês com dois totais: barras, histórico e calendário somam "Para terceiros"; o "saiu" e a poupança não                                                          | D       | Alta  | P/M  | Feito: barras (#221), calendário, histórico e "N% sem categoria"                                                                                                                                                    |
| 5   | "Aporte" com duas definições, e "No mês ▲ R$ X a mais" mostra aporte como ganho (conferido em `net-worth-history-card.tsx:43`)                                           | D, I, F | Alta  | M    | Um só "dinheiro novo" (compras − vendas); rótulo neutro "colocou"; separar "colocou" e "valorizou"                                                                                                                  |
| 6   | Finanças fora da barra do celular; "Adicionar" só no celular                                                                                                             | U       | Alta  | P    | Barra: Início, Finanças, +, Posições, Mais; botão "+ Adicionar" no cabeçalho do desktop                                                                                                                             |
| 7   | Visão geral não é o retrato da vida inteira: patrimônio líquido é o 12º bloco no celular; sem gasto do mês, "o que pagar", "quanto rendeu" nem botão de cotações no topo | U, F    | Alta  | G    | Topo com patrimônio líquido e chips; "Este mês: entrou, gastou, sobrou"; "Próximos 7 dias"; "rendeu X% em 12 meses; o CDI rendeu Y%"; "Ver quanto cresceu"; avisos recolhidos (topo feito; falta reordenar o resto) |
| 8   | Ninguém sabe quem vê os dados: login diz "no seu computador", "apagar para sempre" sem o prazo dos backups                                                               | F       | Alta  | M    | Cartão "Quem vê o quê" no topo da Conta (administrador, o que sai do app, backups); texto decidido pelo dono                                                                                                        |
| 9   | Falta CAGR, "% do CDI" e ano × IPCA/Ibovespa                                                                                                                             | D, I    | Alta  | P/M  | StatRow "ao ano" e "% do CDI"; `ReturnsYear` com IPCA e Ibovespa                                                                                                                                                    |
| 10  | Crescimento ano a ano e patrimônio multi-ano a mercado; três "patrimônios" com bases diferentes                                                                          | I, D    | Alta  | G    | Série de patrimônio líquido a mercado por fim de mês com a definição do topo; tabela por ano (inicial + aportes + rendimento = final); simulador e metas partem dela (depois do 5)                                  |

Também altos, fora do top 10: metas em três telas e sem ritmo real (U, I; ver Telas e Investimentos) e poupança em 12 meses com destino do dinheiro (D; ver Gastos).

## Coerência das definições (D)

| Achado                                                                                                | Grav. | Esf. | Onde                                                                      |
| ----------------------------------------------------------------------------------------------------- | ----- | ---- | ------------------------------------------------------------------------- |
| Ponte "Por que difere do estimado de hoje?" põe a reserva em "Outras diferenças"                      | Média | P    | `lib/net-worth-history.ts:83`, `net-worth-history-card.tsx:139`           |
| "Média" com janelas diferentes (5, 3, 12 meses; 11 meses e uns dias nos proventos; 365 dias no Bazin) | Média | M    | `finance/summary.py:34`, `domain/income.py:95`, `portfolio/metrics.py:79` |
| Três "ganho total" sem ponte (Hero, Análise e cascata)                                                | Média | P    | `overview.tsx:284`, `analysis-view.tsx:224`, `lib/insights.ts:138`        |

## Investimentos e crescimento (I, D)

| Achado                                                                                                                                           | Grav. | Esf. | Onde                                                |
| ------------------------------------------------------------------------------------------------------------------------------------------------ | ----- | ---- | --------------------------------------------------- |
| Retorno e contribuição por classe e por ativo (o que puxou o resultado)                                                                          | Média | M    | `routes/returns.py:98`, `analise/rankings-card.tsx` |
| Retrato em data passada (hoje × 31/12 × 12 meses atrás; alocação no tempo) com `positions_at`                                                    | Média | M    | `routes/ledger.py:201`                              |
| Metas e simulador com o ritmo real ("no ritmo atual você chega em MM/AAAA"); simulador pré-preenchido com aporte médio, retorno realizado e IPCA | Alta  | M    | `simulator-card.tsx:97`, `goals-card.tsx:112`       |
| Aporte mensal planejado e cumprido, persistido                                                                                                   | Média | M    | `metas/contribution-card.tsx:32`                    |
| Risco: queda atual contra o pico, tempo de recuperação, volatilidade, pior 12 meses                                                              | Média | P/M  | `returns-card.tsx:278`                              |
| "E se eu vender?" com IR, reaproveitando o motor mensal                                                                                          | Média | M    | `imposto/monthly-tax.tsx`                           |
| Relatório anual do investidor (patrimônio 31/12, rentabilidade, aportes, proventos, IR, alocação)                                                | Média | M    | `fechamento/`, `imposto/accountant-package.tsx`     |
| Estresse por classe ("se a bolsa cair X%")                                                                                                       | Baixa | P/M  | `concentration-card.tsx`                            |
| Vendas sem subtotal por ano/ativo e custos de negociação não somados (**Feito em 2026-12-16**)                                                   | Baixa | P    | `carteira/positions-view.tsx:330`                   |

## Proventos e renda passiva (I, D)

| Achado                                                                                         | Grav. | Esf. | Onde                                                    |
| ---------------------------------------------------------------------------------------------- | ----- | ---- | ------------------------------------------------------- |
| DY da carteira sobre valor de mercado; yield on cost anualizado pelo tempo de posse            | Média | M    | `domain/income.py:137`, `proventos/income-view.tsx:338` |
| Evolução: ano contra ano %, colunas por classe em 24 meses, renda de ativos já vendidos        | Média | M    | `application/income_analysis.py:176`                    |
| Renda passiva só com proventos em reais: faltam aluguel, juros de renda fixa e dólar pela PTAX | Média | M    | `goals-card.tsx:113`, `net-worth-card.tsx:111`          |

## Gastos e poupança (D, U)

| Achado                                                                                                             | Grav. | Esf. | Onde                                                       |
| ------------------------------------------------------------------------------------------------------------------ | ----- | ---- | ---------------------------------------------------------- |
| Poupança em 12 meses e destino do dinheiro (gasto, aporte, sobra); categoria padrão "Investimentos"                | Alta  | M    | `finance/summary.py:34`, `domain/finance/categories.py:21` |
| Cartão "Gastos de [mês]" na Visão geral com as 3 maiores categorias; convite para quem não tem conta               | Alta  | M    | `components/finance-month.tsx:77`                          |
| Agenda agrupada (hoje, semana, mês, depois) com subtotais; "Para fazer" inclui fatura e orçamento                  | Alta  | M    | `agenda/agenda-view.tsx:129`, `dashboard-cards.tsx:186`    |
| Fechamento sem patrimônio, rentabilidade do mês nem "% sem categoria"; atalho na Visão geral nos primeiros 10 dias | Média | P/M  | `fechamento/month-close-view.tsx:182`                      |

## Telas (U)

| Achado                                                                                                                       | Grav. | Esf. | Onde                                                                                    |
| ---------------------------------------------------------------------------------------------------------------------------- | ----- | ---- | --------------------------------------------------------------------------------------- |
| Metas em três telas: página única com abas (patrimônio e renda, por ativo, objetivos) e cartão-resumo na Visão geral         | Alta  | G    | `net-worth-card.tsx:263`, `metas/magic-view.tsx:95`, `objetivos/objectives-view.tsx:33` |
| Erros silenciosos em `FinanceCard` e `GoalsCard`; esqueleto da reserva sem `role="status"`                                   | Média | P    | `overview.tsx:649`, `goals-card.tsx:33`                                                 |
| Análise com 13 blocos sem índice; filtro de classe não vale para Composição e Concentração (feito: índice e aviso do filtro) | Média | M    | `analise/analysis-view.tsx:73`                                                          |
| Posições sem totais no topo; metas por classe abrem antes da lista (feito)                                                   | Média | M    | `carteira/positions-view.tsx:69`                                                        |
| Links de texto com cerca de 20 px de altura; abas de Finanças sem indício de rolagem (feito)                                 | Média | P    | `objetivos/objectives-view.tsx:201`, `financas/finance-view.tsx:106`                    |
| Quem só usa Finanças vê primeiro "Por onde você quer começar?" (feito)                                                       | Média | P    | `overview.tsx:87`                                                                       |
| Menu: grupos e ícones repetidos; "Pelo valor" sem sentido para a pessoa (feito)                                              | Baixa | P    | `app-shell.tsx:55`                                                                      |
| Família: primeiro uso com dois cartões vazios e o formulário por último (feito)                                              | Baixa | P    | `familia/family-view.tsx:49`                                                            |
| Ocultar valores ainda mostra proporções em barras e no gráfico de proventos                                                  | Baixa | P    | `overview.tsx:409`, `summary-tab.tsx:202`                                               |

## Usuário final (F)

| Achado                                                                                                                                                                                                                          | Grav. | Esf. | Onde                                                                                                                            |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ----- | ---- | ------------------------------------------------------------------------------------------------------------------------------- |
| Glossário com 8 termos, recolhido no fim; faltam patrimônio líquido, taxa de poupança, PTAX, aporte, classe, PM, rebalancear, p.p. (feito: 15 termos e "?" ao lado)                                                             | Média | M    | `lib/glossary.ts:2`, `dashboard-cards.tsx:86` → "?" ao lado de cada termo                                                       |
| Dois "patrimônios" que se contradizem no texto (reserva fora no Hero, dentro no líquido)                                                                                                                                        | Média | P    | `overview.tsx:302`, `lib/glossary.ts:31`, `net-worth-card.tsx:131` → "Investimentos hoje" e "Tudo o que tenho menos o que devo" |
| Posições só pelo código (ITSA4), sem nome                                                                                                                                                                                       | Média | M    | `carteira/result-view.tsx:145`, `lib/api.ts:15`                                                                                 |
| Primeira importação da B3: link não clicável, termos sem tradução, "Desfazer" com 6 frases (feito)                                                                                                                              | Média | M    | `importar/import-view.tsx:153`, `:332`                                                                                          |
| Proventos: painéis técnicos antes dos números; "data com", "Data-ex", "Yield on cost", JCP sem explicação                                                                                                                       | Média | P    | `proventos/income-view.tsx:93`, `auto-sync.tsx:50`                                                                              |
| "Para fazer" parece ordem de compra e diz "Tudo em dia" com fatura ou DARF vencendo                                                                                                                                             | Média | P    | `dashboard-cards.tsx:148`, `:193`                                                                                               |
| Familiar começando sozinho: pessoas só por e-mail; "peça a quem administra" sem dizer quem; comandos Docker na tela pública de servidor fora do ar (feito: textos e comandos só fora de produção; pessoas por e-mail continuam) | Média | M    | `familia/family-view.tsx:65`, `auth-screen.tsx:252`, `service-status.tsx:42`                                                    |

Pontos bons citados: "O mês em poucas palavras" do Fechamento, a prévia do extrato em Finanças e o "Tirar acesso" da Família.

## Ordem sugerida

1. Correções pequenas que evitam decisão errada ou travam a família: itens 1, 2, 3, 4 e 6 do top 10, mais os textos baratos do usuário final (glossário, proventos, "Para fazer").
2. Definições únicas: "dinheiro novo", patrimônio a mercado e janela de 12 meses fechados (itens 5 e 10), com ADR.
3. Crescimento: CAGR e % do CDI, ano a ano, retorno por classe (itens 9 e 10).
4. Nova Visão geral, "Quem vê o quê" e Metas unificadas (itens 7 e 8), com QA no navegador quando o Docker estiver ligado.
5. Proventos, poupança e relatório anual.

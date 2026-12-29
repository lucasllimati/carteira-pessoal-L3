# Plano: visão consolidada, gráficos e funcionalidades novas (2026-11-30)

Pedido do dono, depois da rodada de usabilidade: "implemente todas as melhorias sugeridas", ou seja, as próximas implementações, os gráficos e as funcionalidades propostos na conversa. É muita coisa para um PR só. Por isso vira fases, uma por PR, na ordem de valor. As fases que trazem fonte externa, dependência nova, infraestrutura ou permissão entre pessoas ganham uma ADR antes do código.

Regras de todas as fases:

- dinheiro como string decimal e contas em centavos (`lib/decimal.ts`); `number` só para desenhar;
- gráficos pela skill `dataviz`: um eixo, legenda, dica no hover/foco, tabela para leitor de tela, nunca só cor;
- "ocultar valores" esconde números e também o que o desenho entrega (direção, proporção);
- só a **carteira principal** é patrimônio real (ADR 0009): as de acompanhamento e simulação ficam fora das somas da pessoa;
- testes primeiro no domínio e nas funções puras; QA no navegador com a skill `qa-browser`.

## Fases

| Fase | Entrega | Fonte / dependência | Estado |
| --- | --- | --- | --- |
| 1. Visão consolidada | Patrimônio líquido (investimentos da carteira principal + reserva + contas − faturas) com a composição em barra; taxa de poupança; reserva medida em meses de gasto; quanto dos gastos os proventos cobrem | Dados que já existem | feito (PR #64) |
| 2. Rentabilidade | Carteira × CDI × IPCA × Ibovespa em base 100; tabela de rentabilidade mês a mês; maior queda; patrimônio em reais com o dólar do dia | BCB (CDI, IPCA, PTAX) e Ibovespa (opt-in); ADR nova | rentabilidade, mês a mês e maior queda feitos (ADR 0015); patrimônio em reais pela PTAX (2026-12-04, ADR 0016) e comparação com dólar e S&P 500 (2026-12-05) feitos; carteira inteira em reais com o dólar pela PTAX de cada dia (ADR 0019, 2026-12-08) |
| 3. Finanças F3 | Orçamento × gasto com aviso; recorrências e assinaturas esquecidas; saldo projetado de 12 meses; parcelas comprometidas por mês; limite do cartão; categorias mês a mês; calendário de gastos | Plano `2026-11-23-finance-hub.md` | orçamento (F3a), previsão com 12 meses e parcelas (F3b), regras (F3c) e assinaturas pelo histórico feitos; feito (saldo projetado, limite do cartão, categorias mês a mês e calendário de gastos incluídos) |
| 4. Proventos e metas | Agenda de proventos (data com e pagamento); projeção de 12 meses; renda passiva × meta; metas de patrimônio e reserva com prazo; simulador "aportando R$ X por mês, quando chego a R$ Y" | Anúncios da B3 (já usados) | simulador feito (Análise); agenda (pagamentos registrados) e projeção de 12 meses feitas em Proventos; metas salvas de patrimônio e renda passiva feitas; anúncios com data com futura guardados (04/12) e, desde 08/12, na projeção como "anunciado", separado do lançado e do estimado |
| 5. Gráficos da carteira | De onde veio o patrimônio (cascata: aportes, valorização, proventos, vendas); alocação atual × meta; concentração (mapa de blocos classe → ativo) | Dados que já existem | feito: cascata do ganho e mapa de blocos na Análise; alocação × meta já existia (barra com o traço da meta em Posições) |
| 6. Fechamento do mês | Página do mês com patrimônio, aportes, proventos, gastos, sobra, taxa de poupança e destaques; impressão em PDF pelo navegador | Fases 1 a 5 | feito: página `/fechamento` (patrimônio do mês fica para quando houver histórico de Finanças) |
| 7. Avisos (PWA) | Data com, DARF, fatura vencendo, orçamento estourado | Web Push; ADR nova (chaves VAPID, o que sai do aparelho) | em parte: Agenda com arquivo de calendário `.ics` (2026-12-05); o push espera o HTTPS (M6 em `2026-12-07-pendencias.md`) |
| 8. Notas de corretagem | Leitor do PDF SINACOR com custos exatos e IR retido | Dependência de leitura de PDF; ADR + skill `new-connector` | feito (2026-12-04 e 2026-12-05, ADR 0017), com o IRRF da nota na apuração; aluguel no plano `2026-12-04-brokerage-notes.md` |
| 9. Família | Visão consolidada só de leitura, com convite e permissão explícita, registrada em auditoria | ADR + `security-auditor` (autorização entre pessoas) | em parte: compartilhar uma carteira só para ver (2026-12-05, ADR 0018) e convite de cadastro (2026-12-06); falta a visão consolidada da família |

## Fase 1: visão consolidada

- **Patrimônio líquido (em reais):** investimentos da carteira principal (`net_worth` do resumo, sem a reserva) + reserva de emergência + contas de Finanças − o que os cartões devem. Aparece na Visão geral **só quando a carteira em uso é a principal**. Nas outras carteiras, explica que a soma da pessoa usa a principal. A composição vai numa barra de partes do todo, com legenda e valores escritos.
  - Risco conhecido: se a reserva também estiver cadastrada como conta em Finanças, ela conta duas vezes. A composição mostra cada parte para a pessoa perceber.
  - Dólar: fica fora até a fase 2 trazer a PTAX do dia (a tela avisa quando houver).
- **Taxa de poupança:** (receitas − gastos) ÷ receitas, sem transferências, nos meses fechados da série de 6 meses. Aparece no Resumo de Finanças (no mês) e na Visão geral (média).
- **Reserva em meses:** valor da reserva ÷ gasto médio dos meses fechados.
- **Proventos × gastos:** média mensal dos proventos dos últimos 12 meses ÷ gasto médio, em %.
- Tudo calculado na web a partir das respostas que já existem: carteira, reserva, `GET /finance/summary` e proventos. Nada novo na API.

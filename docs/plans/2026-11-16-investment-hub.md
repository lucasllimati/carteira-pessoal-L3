# Central de investimentos: lançamentos, classes, metas, proventos e evolução

**Status:** em implementação na branch `feat/investment-hub`, empilhada sobre `feat/visual-identity` (PR #22).
**Pedido:** deixar o app completo para centralizar e atualizar tudo num lugar só. Referências: as telas do Investidor10, StatusInvest e Mobills em `img-exemplo/`, usadas só como ideias de layout; nenhum dado delas entra no projeto.

## Por quê

Hoje o app só importa arquivos e mostra as posições. Para centralizar tudo, a pessoa precisa conseguir:

- lançar compras e vendas à mão (Nomad, ajustes) e corrigir;
- ver a carteira por classe (Ações, FIIs, ETFs, exterior), com metas e onde aportar;
- registrar e importar proventos, e acompanhar a renda mês a mês;
- ver a evolução do que aplicou ao longo do tempo;
- saber o que mudou na conta (auditoria, último item obrigatório antes da família).

## Escopo desta fase (A)

| Bloco           | Entrega                                                                                                                                                                                                                                                                                                                                             |
| --------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Lançamentos     | `/lancamentos`: gráfico de aportes por mês (compras × vendas), extrato com busca, novo, editar e excluir lançamento manual. API `GET/POST /trades`, `PUT/DELETE /trades/{id}`, com o ledger revalidado a cada mudança.                                                                                                                              |
| Classes e metas | A classe de cada ativo é sugerida pelo código e editável (`PUT /assets/{ticker}`). As posições ficam agrupadas por classe, com a % atual contra a meta. As metas por classe e moeda usam `PUT /allocation/targets`, e o plano de aporte (`POST /allocation/plan`, valor no corpo, nunca na URL) mostra quanto colocar em cada classe, só comprando. |
| Proventos       | `/proventos`: indicadores (12 meses, média mensal, total, este mês), barras por mês, histórico ano × mês, ranking por ativo com yield on cost e lista com cadastro e exclusão manual. Importação do Excel de **Movimentação** da B3 (dividendos, JCP e rendimentos) pelo mesmo `POST /imports`.                                                     |
| Evolução        | `GET /portfolio/history`: aportes por mês e valor aplicado acumulado por moeda, derivados do ledger. Gráfico na visão geral.                                                                                                                                                                                                                        |
| Auditoria       | Tabela `audit_events` (ação + resumo, sem valores), gravada em cada mudança. "Atividade recente" em `/conta`, incluída na exportação.                                                                                                                                                                                                               |
| Navegação       | Proventos e Lançamentos saem do "em breve". No celular, botão central "+" com novo lançamento, novo provento e importar.                                                                                                                                                                                                                            |

**Fora desta fase (B em diante):**

- Valor de mercado histórico e rentabilidade contra CDI/IBOV (cotações históricas, ADR nova).
- IR: DARF mensal, isenção de R$ 20 mil e IRPF, com a skill `tax-rules` e o `tax-validator`.
- Metas de patrimônio com data estimada.
- Renda fixa e Tesouro.
- Finanças (OFX).
- Consolidação BRL+USD com câmbio datado.

## Decisões (padrões; reversíveis)

1. **Classe sugerida pelo código, sempre editável.**
   - BRL: final 3 a 8 → Ações; finais 32/33/34/35/39 → BDRs; final 11 → FIIs, salvo listas curtas de ETFs e units conhecidos.
   - USD: listas curtas de ETFs e REITs conhecidos; o resto vira Stocks.
   - A escolha da pessoa fica em `assets` e vence a sugestão.
2. **Metas por moeda.** Reais e dólares continuam patrimônios separados (sem câmbio). A soma das metas de uma moeda tem que dar 100%.
3. **Plano de aporte só compra.** Divide o aporte pelos déficits até a meta, proporcionalmente. Se sobrar, divide pela meta. Centavos são distribuídos para a soma bater exatamente.
4. **Proventos guardam o valor recebido como informado** (B3 ou pessoa); o app não calcula IR de JCP. Dedupe por data, ativo, tipo, valor e ordem de ocorrência.
5. **Lançamento manual** tem `import_id` nulo. Editar ou excluir só vale para lançamentos manuais; os importados saem desfazendo a importação. A `dedupe_key` do manual usa a mesma fórmula da importação, então importar depois o mesmo negócio não duplica.
6. **Gráficos em SVG próprio** (barras e área), sem biblioteca nova. Seguem a skill `dataviz`:
   - uma cor por série;
   - tooltip no hover e no foco;
   - tabela ou resumo textual como alternativa.
7. **Auditoria sem valores:** ação, ticker ou nome do arquivo, e data. Apagar a conta apaga a auditoria junto (LGPD).

## Ordem de implementação

1. QA do que existe (Playwright + axe) e correções.
2. Domínio (TDD + hypothesis): `calendar.YearMonth`, `portfolio.classes`, `portfolio.rebalance`, `portfolio.history`, `income`.
3. Persistência: migração 0002 (`assets`, `allocation_targets`, `income_events`, `audit_events`) e repositórios.
4. Casos de uso e rotas, com testes de isolamento entre usuários.
5. Leitor do Excel de Movimentação da B3, testado com planilhas sintéticas montadas no próprio teste (como o de Negociação).
6. Web: cliente, gráficos, páginas e navegação.
7. Docs (dicionário de dados, threat model, fluxos, READMEs), `/security-check`, revisão e QA final.

# Renda fixa e outros, reserva de emergência e carteira pelo extrato de Movimentação

> **Para agentes:** execute tarefa a tarefa com `superpowers:executing-plans` (TDD, commits pequenos).

**Status:** em implementação na branch `feat/holdings-reserve-movimentacao`, empilhada sobre `feat/investment-hub` (PR #24).

**Objetivo:** centralizar todo o patrimônio, incluindo o que não tem código na bolsa (renda fixa, Tesouro, fundos, cripto e saldo em conta), separar a reserva de emergência do patrimônio sem perder o controle do rendimento e montar a carteira só com o Excel de Movimentação da B3.

**Arquitetura:**

- Dois ledgers convivem.
  - O de **negociações** (compras, vendas e agora eventos corporativos) deriva posições e preço médio.
  - O de **investimentos por valor** (aportes, resgates e saldos informados) deriva valor atual e rendimento.
- O leitor de Movimentação passa a emitir negociações, eventos, proventos e movimentos de renda fixa, cada um com o seu destino.

**Pilha:** FastAPI, SQLAlchemy 2.1, Alembic, Postgres (testcontainers), hypothesis; Next 16, Vitest, Playwright + axe.

## Por quê (pedido)

- Mais classes: renda fixa, saldo em banco, cripto e outras.
- Reserva de emergência fora do patrimônio, com o rendimento controlado em algum lugar.
- O extrato v3 (Movimentação da B3 com uma coluna extra "Ticket") só preenchia Proventos. Posições e lançamentos ficavam vazios.

## Como o arquivo real foi lido

A leitura foi local e só da estrutura (cabeçalhos, tipos de linha, contagens e razões). Nenhum valor do arquivo entra no repositório, nos testes ou na documentação; os testes usam planilhas sintéticas montadas no próprio teste.

| Linha da B3 (Movimentação)                                                                            | O que vira                        | Regra                                                                                                                                                                                                        |
| ----------------------------------------------------------------------------------------------------- | --------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Transferência - Liquidação, Crédito com preço                                                         | Compra                            | Data de liquidação, preço unitário, sem custos (o arquivo não traz corretagem nem emolumentos).                                                                                                              |
| Transferência - Liquidação, Débito com preço                                                          | Venda                             | Idem.                                                                                                                                                                                                        |
| Transferência - Liquidação, Débito **sem** preço                                                      | Nada                              | São ações saindo para empréstimo (aluguel): continuam suas.                                                                                                                                                  |
| Crédito com preço que devolve um empréstimo                                                           | Nada                              | Mesmo ativo e quantidade de uma saída sem preço anterior, com linha "Empréstimo" da mesma quantidade até 3 dias antes.                                                                                       |
| Desdobro (Crédito)                                                                                    | Evento `split`                    | Soma a quantidade recebida; custo total igual.                                                                                                                                                               |
| Grupamento (Crédito)                                                                                  | Evento `reverse_split`            | A quantidade passa a ser a informada (soma das linhas do dia); custo total igual.                                                                                                                            |
| Bonificação em Ativos (Crédito)                                                                       | Evento `bonus`                    | Soma a quantidade; custo = quantidade × custo unitário informado pela companhia (Lei 9.249/1995, art. 10, § 1º). O arquivo não traz esse custo: o evento entra **com custo pendente** até a pessoa informar. |
| Atualização (Crédito)                                                                                 | Evento `subscription`             | Recibo de subscrição convertido em ações ou cotas. Soma a quantidade; custo = preço de subscrição, também pendente até ser informado.                                                                        |
| Leilão de Fração (Crédito com preço)                                                                  | Venda da fração                   | Na data do leilão. A classificação fiscal fica em aberto (dúvida 6); para posição e PM, baixa a fração com custo proporcional.                                                                               |
| Fração em Ativos (Débito)                                                                             | Nada                              | Informativa; a baixa acontece no leilão.                                                                                                                                                                     |
| Dividendo, JCP, Rendimento                                                                            | Provento                          | Como já era.                                                                                                                                                                                                 |
| APLICAÇÃO, COMPRA / VENDA, Compra (renda fixa, Crédito)                                               | Aporte num investimento por valor | O investimento é identificado pelo texto do Produto e criado na primeira vez (classe Tesouro Direto se começar com "Tesouro"; senão, Renda fixa).                                                            |
| VENCIMENTO, RESGATE ANTECIPADO, Resgate (renda fixa, Débito)                                          | Resgate                           | Valor da Operação.                                                                                                                                                                                           |
| Direitos e recibos de subscrição, Cessão de Direitos, Empréstimo, Reembolso, Transferência (custódia) | Nada                              | Contados no resumo como "ignoradas" e listados por tipo.                                                                                                                                                     |

## Decisões (padrões, reversíveis)

1. **Classes novas:**
   - Renda fixa (`renda_fixa`), Tesouro Direto (`tesouro`), Fundos (`fundos`), Cripto (`cripto`) e Saldo em conta (`caixa`).
   - Em reais, todas valem. Em dólares valem Renda fixa, Cripto e Saldo em conta, além das que já existiam.
   - Ativos com código também podem usar as classes novas (um ETF de cripto, por exemplo).
2. **Investimento por valor:**
   - Cadastro: nome, classe, moeda e instituição (opcional), mais a marca "reserva de emergência".
   - Movimentos: aporte, resgate e **saldo informado** (o valor atual naquela data).
   - O rendimento sai dos saldos informados:
     - saldo informado: rendimento += saldo − valor anterior; valor = saldo;
     - resgate maior que o valor: o excesso é rendimento e o valor zera;
     - sem nenhum saldo informado: valor = aportes − resgates.
   - Valor zero com movimentos = encerrado.
3. **Rendimento do mês** = soma dos rendimentos reconhecidos no mês. O % do mês usa o método de Simple Dietz: rendimento ÷ (valor no início + fluxo líquido ÷ 2). Sem base positiva, não há %.
4. **Reserva de emergência:**
   - Os investimentos marcados ficam **fora** do patrimônio, das classes, das metas e do plano de aporte.
   - Meta = custo mensal × meses, por moeda.
   - A página `/reserva` mostra valor, meta, meses cobertos, rendimento (mês, 12 meses e total) e as barras de rendimento por mês.
5. **Patrimônio** = posições (mercado ou custo) + investimentos por valor fora da reserva, por moeda.
6. **Eventos corporativos** em tabela própria (`corporate_events`) e no motor de posição.
   - Na mesma data, entram antes das negociações.
   - Desdobro e grupamento sem posição: a linha é recusada.
   - Bonificação e subscrição podem abrir posição.
   - Custo pendente marca a posição (`cost_pending`) até a pessoa informar o custo unitário, o que é possível mesmo em evento importado: só completa o lançamento, sem editar derivados.
7. **Importação tolerante só na Movimentação:**
   - Uma compra, venda ou evento novo que não fecha (venda maior que a posição porque o histórico começa no meio, ou compra e venda no mesmo dia) é recusado e listado com o motivo; o resto entra.
   - Se um lançamento **já salvo** quebrar, a importação inteira é desfeita, como antes.
8. **Duas fontes sem duplicar:**
   - Uma liquidação da Movimentação casa com um negócio de outra fonte quando batem ativo, lado, quantidade e preço, com o pregão até 7 dias antes da liquidação. Nesse caso é ignorada.
   - O inverso vale ao importar Negociação ou CSV depois.
9. **Resultado da importação com resumo por tipo:** quantos lançamentos, eventos, proventos e movimentos de renda fixa entraram, quantas linhas foram ignoradas por tipo e avisos (custos pendentes).
10. Desfazer a importação apaga tudo que veio dela, inclusive investimentos criados por ela que ficarem sem movimentos.

## Global Constraints

- Dinheiro em `Decimal`/`NUMERIC(20,2)`, preço `NUMERIC(20,8)`, quantidade `NUMERIC(28,10)`; JSON com string decimal.
- Todo dado por `user_id` da sessão; recurso alheio = 404; endpoint novo com teste de isolamento.
- Idempotência por `dedupe_key` (fórmula das negociações congelada).
- Mutação com `require_web_client` e auditoria sem valores.
- Tetos por conta:
  - 500 investimentos por valor;
  - 50.000 movimentos;
  - 10.000 eventos.
- UI em pt-BR, modo "ocultar valores", estados de carregando, vazio e erro, 360 px, AA.

## Review Focus

- Planilha com empréstimo de ações: a saída e a volta não podem mudar a quantidade (teste do leitor com a sequência sintética completa).
- Extrato que começa no meio do histórico: uma venda sem compra anterior é recusada com motivo, e o resto entra (teste da aplicação).
- Importar Negociação e Movimentação do mesmo período não duplica a posição (teste da aplicação nas duas ordens).
- Resgate maior que o valor (vencimento com juros) vira rendimento, e o valor nunca fica negativo (hypothesis).
- Reserva fora do patrimônio, das classes e do plano de aporte (teste da rota `/portfolio` e do plano).

---

### Tarefa 1: domínio

**Arquivos:**

- `domain/portfolio/classes.py` (classes novas por moeda);
- `domain/holdings.py` (novo);
- `domain/ledger.py` (`CorporateEvent`, `CorporateEventKind`);
- `domain/portfolio/position.py` (eventos, `cost_pending`, `apply_candidates`);
- `domain/portfolio/history.py` (eventos no valor aplicado);
- testes espelhados.

**Interfaces:**

- `HoldingEntry(entry_date, kind: HoldingEntryKind, amount: Money)`, com `HoldingEntryKind` = `deposit`, `withdrawal` ou `balance`.
- `summarize_holding(entries) -> HoldingSummary`, com estes campos:
  - `deposits`, `withdrawals`, `current_value`, `yield_amount`;
  - `yield_pct` (rendimento ÷ aportes);
  - `as_of` (último saldo informado);
  - `closed`.
- `monthly_yield(entries, until: YearMonth) -> list[MonthYield(month, amount, pct)]`.
- `CorporateEvent(event_date, ticker, kind, quantity, unit_cost: Money | None, currency)`.
- `apply_candidates(existing, candidates) -> CandidateOutcome(accepted: list[int], rejected: list[tuple[int, str]])`. Levanta erro se um lançamento já salvo falhar.

**Testes:**

- desdobro mantém o custo;
- grupamento define a quantidade;
- bonificação pendente marca `cost_pending`;
- venda depois herda a marca;
- rendimento com resgate acima do valor;
- propriedade: valor atual = aportes − resgates + rendimento, e valor ≥ 0.

### Tarefa 2: persistência

**Arquivos:**

- `models.py`;
- migração `0003`;
- `repositories.py`;
- `tests/adapters/test_repositories_holdings.py`.

**Tabelas:**

- `holdings`: id, user_id, name, asset_class, currency, institution, is_emergency_reserve, source_ref;
- `holding_entries`: id, user_id, holding_id, import_id, entry_date, kind, amount, dedupe_key;
- `corporate_events`: id, user_id, import_id, event_date, ticker, kind, quantity, unit_cost, currency, dedupe_key;
- `reserve_goals`: user_id, currency, monthly_cost, months.

Os CHECK de classe de `user_asset_classes` e `allocation_targets` passam a aceitar as classes novas.

**Repositórios:**

- `HoldingRepository`;
- `CorporateEventRepository`;
- `ReserveRepository`;
- `LedgerRepository.list_ledger(user_id)`, com negociações e eventos;
- `LedgerRepository.list_trade_sources(user_id)`, para casar fontes.

### Tarefa 3: leitor de Movimentação

**Arquivos:**

- `adapters/connectors/b3_movimentacao/parser.py`;
- `base.py`, onde `ParseResult` ganha `events`, `fixed_income`, `skipped`, `trade_lines` e `event_lines`;
- `tests/adapters/test_b3_movimentacao.py`.

**Testes:** com planilhas sintéticas, um por linha da tabela acima, incluindo a sequência completa de empréstimo e a coluna extra "Ticket".

### Tarefa 4: casos de uso e rotas

**Arquivos:**

- `application/holdings.py`, `application/corporate_events.py` e `application/reconcile.py` (casar fontes);
- `application/imports.py` (Movimentação completa, resumo);
- `application/allocation.py` e `api/routes/portfolio.py` (patrimônio, classes e plano com investimentos por valor);
- `application/account.py` (exportação v3);
- rotas `holdings.py`, `corporate_events.py`, `reserve.py`.

**Rotas:**

- `GET /holdings`, `POST /holdings`;
- `GET/PUT/DELETE /holdings/{id}`;
- `POST /holdings/{id}/entries`, `DELETE /holdings/{id}/entries/{entry_id}`;
- `GET/POST /corporate-events`, `PUT/DELETE /corporate-events/{id}`;
- `GET/PUT/DELETE /reserve/goal/{currency}`.

**Testes:** isolamento entre usuários em todas as rotas.

### Tarefa 5: web

- Cliente e tipos.
- Classes novas.
- Página `/renda-fixa` (lista por classe, cadastro, aporte, resgate, atualizar saldo, histórico e rendimento).
- Página `/reserva`.
- Visão geral:
  - patrimônio com os investimentos por valor;
  - cartão da reserva;
  - vazio só sem nada.
- Selo "custo a informar" nas posições.
- Eventos em Lançamentos (informar custo, novo evento).
- Resumo da importação por tipo.
- Navegação e "+" no celular.

### Tarefa 6: documentação, segurança e QA

- READMEs, dicionário de dados, fluxos, threat model, ADR 0004 (dois ledgers e importação tolerante), dúvida fiscal 6 atualizada e roadmap.
- `/security-check` e `security-auditor`.
- QA com Playwright e axe.

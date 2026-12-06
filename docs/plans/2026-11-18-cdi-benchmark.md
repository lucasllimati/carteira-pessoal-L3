# Rendimento comparado ao CDI e aviso de saldo desatualizado

> **Para agentes:** execute com `superpowers:executing-plans` (TDD, commits pequenos).

**Status:** em implementação na branch `feat/cdi-benchmark`, empilhada sobre `feat/holdings-reserve-movimentacao`.

**Objetivo:** dizer se a reserva e a renda fixa estão rendendo bem, em "% do CDI", e lembrar de atualizar os saldos, já que o rendimento só aparece com eles.

**Arquitetura:**

- Rendimento por **período entre dois saldos informados**, pelo método de Modified Dietz: os aportes são ponderados pelos dias.
- O CDI é composto **dia a dia no mesmo período**, pela série 12 do SGS do Banco Central.
- A comparação continua certa mesmo para quem informa o saldo a cada dois ou três meses.

## Decisões (padrões, reversíveis)

1. **Fonte:** série SGS 12 (CDI diário, % a.d.).
   - **O que vai na consulta:** só o código da série e o intervalo de datas, sem nenhum dado da pessoa (ADR 0005).
   - **Opt-in:** a consulta é feita sem pedir confirmação, mas pode ser desligada (`BENCHMARKS_ENABLED=false`).
   - **Se falhar:** a tela segue sem a comparação.
2. **Cache:** dias já publicados ficam na tabela global `index_rates` e não são buscados de novo. O fim do intervalo é pedido de novo no máximo a cada 6 horas.
3. **Convenção dos dias:** o saldo é o do fim do dia, então o período de S a E rende o CDI dos dias úteis d com S ≤ d < E (a taxa de um dia vale até o dia útil seguinte).
4. **Período:**
   - **Fim:** o saldo informado, ou o resgate que zerou o investimento.
   - **Início:** o saldo anterior, ou o primeiro aporte.
   - **Base:** valor inicial + aportes − resgates, ponderados por (dias até o fim ÷ dias do período).
5. **Comparações:**
   - **Último período:** o mais recente sozinho.
   - **12 meses:** períodos que terminam nos últimos 365 dias, encadeados.
   - **Medida:** "% do CDI" = rendimento ÷ CDI × 100, só com CDI positivo.
   - **Na reserva:** média dos "% do CDI" de cada investimento, ponderada pelo valor atual.
6. **% do mês no gráfico:** passa a ser calculado por Modified Dietz, pelos dias dentro do mês civil.
7. **Saldo desatualizado:** sem saldo informado há mais de 35 dias (ou nunca), em investimento aberto. É um aviso nas telas de Renda fixa e outros, Reserva e Visão geral, com atalho para atualizar.

## Tarefas

1. **Domínio** (`domain/holdings.py`, `domain/benchmark.py`; TDD + hypothesis):
   - `valuation_periods`;
   - % do mês por Modified Dietz;
   - `compound_pct(diários, início, fim)`;
   - `compare_periods(períodos, diários, desde)`.
2. **Dados:**
   - migração `0004` (`index_rates`, global, sem `user_id`);
   - `IndexRateRepository`;
   - adaptador `adapters/market_data/bcb.py`: timeout, User-Agent genérico, sem redirect nem proxy do ambiente, resposta limitada e validada (data dd/mm/aaaa, taxa entre 0 e 1% a.d.).
3. **Aplicação e API:**
   - `application/benchmark.py` (cache + busca);
   - `vs_cdi` em `GET /holdings/{id}` e `cdi` em `GET /reserve` (só BRL);
   - provedor falso nos testes (sem rede).
4. **Web:**
   - bloco "Comparado ao CDI" no detalhe;
   - "% do CDI" na reserva e na lista da reserva;
   - aviso de saldo desatualizado (`lib/holdings.ts`, testado).
5. **Documentação:** ADR 0005, threat model, dicionário de dados, READMEs; QA com Playwright e axe.

# Provento por cota, recalculado quando o passado muda

**Pedido (dono, 2026-12-14):** corrigir uma compra antiga (ex.: HGLG11 de 10 para 1000 cotas em 2020) tem de refazer tudo dali para frente: a quantidade ao longo do tempo, o patrimônio **e os proventos**. Posições, preço médio, IR e séries já são refeitos do ledger a cada pedido (ADR 0006); os proventos não, porque cada linha guarda só o total em reais.

**Decisão (aprovada):**

- O provento lançado à mão pode ser **por cota**: valor por cota + data com. A quantidade é a posição no fim da data com (mesma regra do estimado, ADR 0011), e o total = por cota × quantidade, em centavos com arredondamento bancário.
- Toda escrita no ledger de um ativo (negociação criada, editada ou excluída, importação, desfazer importação, evento, nota) refaz, na mesma transação, os proventos por cota desse ativo. O gancho é `application/revalidate.py`, que toda escrita já chama.
- Importados do extrato continuam fixos (é o que caiu na conta). Se a quantidade do arquivo não bate com a posição na data com, a central de inconsistências avisa.
- Proventos antigos só com o total continuam fixos; editar e informar a data com e o por cota liga o recálculo.
- Se a correção zerar a posição na data com, o provento fica como estava e vira aviso na central ("provento sem cotas na data com"). Criar ou editar por cota sem posição é recusado (422).

## Tarefas

1. **Domínio** (`domain/income.py`): `IncomeEvent.per_share` (positivo; exige data com e quantidade); `per_share_amount(per_share, quantity) -> Decimal`; `rescale(rows, held) -> RescalePlan` (o que muda e o que ficou sem posição). Testes em `tests/domain/test_income_per_share.py`.
2. **Banco**: migração 0047, `income_events.per_share NUMERIC(20,10)` com CHECK (só manual, com data com e quantidade). Repositório grava e lê `per_share`; `per_share_rows` e `rescale_rows` (troca quantidade, valor e chave).
3. **Aplicação**: `application/income_per_share.py` (`quantity_on`, `priced` para criar/editar, `rescale_income` chamado por `revalidate`). Chave de dedupe refeita no recálculo.
4. **API**: `IncomeIn` aceita `per_share` no lugar de `amount` (um dos dois); `IncomeOut.per_share`. Teste de isolamento mantido.
5. **Central**: `income_issues` (sem cotas na data com; quantidade do extrato diferente da carteira), na `load_issues`.
6. **Web**: formulário de provento com "Por cota" (valor por cota + data com, total calculado pela API), lista mostra "R$ x por cota"; textos da central.
7. **Docs**: ADR 0023, dicionário de dados, fluxos, READMEs.

## Fora do escopo

- Recalcular importados do extrato.
- Converter sozinho os proventos antigos só com total.
- A carteira de demonstração por cota e com mais ativos (PR seguinte).

# 0023. Provento por cota, refeito quando o ledger muda

- **Status:** Aceito
- **Data:** 2026-12-14
- **Decisores:** dono do projeto. Ao corrigir uma compra antiga (10 HGLG11 que eram 1000), esperava que tudo dali para frente mudasse, inclusive os proventos.

## Contexto

Posições, preço médio, IR e séries de valor são refeitos do ledger a cada pedido (ADR 0006). Os proventos não: cada linha guarda o total em reais. Os do extrato da B3 são o que de fato caiu na conta e não devem mudar. Já os lançados à mão costumam ser "R$ x por cota", e com o total fixo uma correção no passado deixava total recebido, dividend yield, yield on cost e relatórios errados. Os estimados do anúncio da B3 (ADR 0011) já seguem a posição, mas só quando a busca roda e só para ações e FIIs.

## Decisão

- O provento lançado à mão pode ser **por cota**: `income_events.per_share` (migração 0047), com a data com obrigatória. A quantidade é a posição no fim da data com (a mesma regra do estimado) e o total = por cota vezes quantidade, em centavos, com arredondamento meio para o par.
- `application/revalidate.py`, que toda escrita no ledger já chama (negociação, importação e seu desfazer, evento, nota), refaz na mesma transação os proventos por cota dos ativos tocados (`application/income_per_share.py`). A chave de dedupe do manual leva o valor e é refeita como numa edição.
- Do extrato: fica o valor do arquivo. Por cota só no manual (check no banco).
- Sem cotas na data com depois de uma correção, o provento fica como estava e a central de inconsistências avisa ("Provento sem cotas na data com"). Criar ou editar por cota sem posição é recusado.
- A central também avisa quando a quantidade do extrato não bate com a carteira: com a data com, compara com ela; sem ela (o extrato da B3 não traz), aceita qualquer posição que a carteira teve nos 45 dias até o pagamento (no começo, depois de cada lançamento do ativo e no pagamento; desde 2026-12-20: antes só as duas pontas, e uma compra entre a data com e o pagamento virava aviso falso).
- Proventos antigos só com o total ficam como estão; editar e informar por cota e data com liga o recálculo. Na web, novo provento começa "por cota".

## Alternativas consideradas

| Alternativa                                    | Por que não                                                                                                             |
| ---------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------- |
| Calcular o total na leitura, sem gravar        | Toda soma de proventos (resumo, DY, análise, IRPF) lê `amount` no banco; mudaria muitas consultas e o desempenho delas. |
| Refazer também os do extrato                   | É o que o banco pagou; mudar sozinho esconderia um lançamento faltando. Melhor avisar.                                  |
| Aviso depois de editar, com botão "recalcular" | Mais um passo para a pessoa; o pedido foi que o passado corrigido valesse sozinho dali para frente.                     |
| Converter os antigos só com total              | Sem a data com não há como saber quantas cotas renderam; adivinhar seria pior.                                          |

## Consequências

- **Positivas:** corrigir o passado vale para os proventos lançados à mão, sem retrabalho; a central mostra o que não fecha.
- **Negativas / custos:** toda escrita no ledger faz mais uma consulta (os proventos por cota dos ativos tocados); um provento por cota muda de valor e de chave sem a pessoa editar (o histórico fica na auditoria da negociação).
- **Revisar quando:** a B3 passar a trazer a data com no extrato, ou se aparecer provento por cota em dólar com câmbio próprio.

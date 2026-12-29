# irrf-005: O IRRF só abate o imposto das operações comuns

- Fonte: Ajuda do programa IRPF 2026, Demonstrativo de Renda Variável, linha "IR fonte (Lei nº 11.033/2004)" (existe no demonstrativo de operações comuns e day trade, não no de FII/Fiagro); [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, § 7º
- Vigência aplicável: Decisão conservadora (dúvida 17): a lei não separa os grupos, mas o programa só tem a linha nas operações comuns.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_withholding_offsets_only_the_common_pool

## Entrada

| data       | operação | ativo        | valor        | resultado   |
| ---------- | -------- | ------------ | ------------ | ----------- |
| 10/06/2026 | venda    | HGLG11 (FII) | R$ 40.000,00 | R$ 1.000,00 |

## Cálculo

1. Imposto do FII: 20% × R$ 1.000,00 = R$ 200,00.
2. IRRF estimado: 0,005% × R$ 40.000,00 = R$ 2,00; não abate o FII e segue para os meses seguintes do ano.

## Esperado

- DARF R$ 200,00; IRRF a compensar R$ 2,00.

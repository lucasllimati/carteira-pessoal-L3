# acoes-003: Prejuízo de um mês abate o ganho dos meses seguintes

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 64; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 709 e 711
- Vigência aplicável: Desde 2015 (IN); prejuízo sem prazo de uso.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_a_loss_is_carried_and_offsets_the_next_gain

## Entrada

| data       | operação | ativo | valor        | resultado              |
| ---------- | -------- | ----- | ------------ | ---------------------- |
| 10/03/2026 | venda    | ação  | R$ 25.000,00 | resultado −R$ 2.000,00 |
| 14/04/2026 | venda    | ação  | R$ 30.000,00 | resultado R$ 5.000,00  |

## Cálculo

1. Março: prejuízo de R$ 2.000,00 carregado; IRRF de R$ 1,25 sobra (mês sem imposto).
2. Abril: R$ 5.000,00 − R$ 2.000,00 = base R$ 3.000,00 → imposto R$ 450,00.
3. IRRF abatido: R$ 1,50 (abril) + R$ 1,25 (março) = R$ 2,75.

## Esperado

- Abril: DARF R$ 447,25, vencimento 29/05/2026 (30 e 31 caem no fim de semana).

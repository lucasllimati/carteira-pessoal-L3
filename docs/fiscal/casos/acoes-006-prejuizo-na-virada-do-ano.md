# acoes-006: Prejuízo de dezembro abate o ganho de janeiro; o IRRF de dezembro, não

- Fonte: prejuízo: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), arts. 59, § 1º e 64; [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 710, 711 e 729; IRRF: [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm), art. 2º, § 7º (caso irrf-002)
- Vigência aplicável: Desde 2015 (IN); prejuízo sem prazo de uso.
- Teste: `apps/api/tests/domain/tax/test_tax_monthly.py`::test_a_december_loss_offsets_the_gain_of_january_but_its_withholding_does_not e ::test_a_loss_from_an_exempt_december_is_still_carried_years_later

## Entrada

| data       | operação | ativo | valor        | resultado    |
| ---------- | -------- | ----- | ------------ | ------------ |
| 09/12/2026 | venda    | ação  | R$ 25.000,00 | −R$ 2.000,00 |
| 13/01/2027 | venda    | ação  | R$ 30.000,00 | R$ 5.000,00  |

## Cálculo

1. Dezembro: prejuízo de R$ 2.000,00 carregado; IRRF de R$ 1,25 sobra e vai para a declaração, não para janeiro.
2. Janeiro: R$ 5.000,00 − R$ 2.000,00 = base R$ 3.000,00 → imposto R$ 450,00.
3. IRRF abatido: só o de janeiro, R$ 1,50.
4. O programa do IRPF não traz o prejuízo do ano anterior para janeiro: a pessoa informa no Demonstrativo da Renda Variável.

## Esperado

- Janeiro: DARF R$ 448,50, vencimento 26/02/2027 (27 e 28 caem no fim de semana).
- Variação: prejuízo de R$ 1.000,00 em dezembro de 2025 com vendas até o limite (mês isento) abate R$ 1.000,00 do ganho de fevereiro de 2027 (imposto R$ 150,00 sobre R$ 2.000,00 de ganho).

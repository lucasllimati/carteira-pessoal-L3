# exterior-004: imposto retido nos EUA no provento estimado

- Fonte: [26 U.S.C. § 871(a)(1)(A)](https://www.law.cornell.edu/uscode/text/26/871) (30% sobre dividendos de fonte americana recebidos por estrangeiro não residente) e [§ 1441(a)](https://www.law.cornell.edu/uscode/text/26/1441) (quem paga retém os 30%). O Brasil não aparece na [lista de tratados do IRS](https://www.irs.gov/businesses/international-businesses/united-states-income-tax-treaties-a-to-z), então não há alíquota reduzida. Páginas lidas em 24/12/2026.
- Vigência no app: desde 01/01/1987 (Internal Revenue Code de 1986), regra `US_DIVIDEND_WITHHOLDING`.
- Onde vale: só na **estimativa** do provento em dólar pelo histórico do Yahoo (ADR 0025). Não entra na apuração do exterior nem no IRPF, que usam o valor e o imposto retido informados pela pessoa (caso exterior-001).
- Testes: `apps/api/tests/domain/test_income_abroad.py` e `apps/api/tests/api/test_income_history_routes.py::test_dollar_estimate_is_net_of_the_us_withholding_and_follows_the_position`.

## Entrada (sintética)

| ativo | quantidade na data com | valor por ação |
| ----- | ---------------------- | -------------- |
| ZZZZ  | 100                    | US$ 0,50       |

## Cálculo

1. Bruto: 100 × US$ 0,50 = US$ 50,00.
2. Retido: 30% × US$ 50,00 = US$ 15,00 (centavos, HALF_EVEN).
3. Líquido estimado: US$ 50,00 − US$ 15,00 = **US$ 35,00**.

## Onde a retenção real pode ser outra (dúvida 34)

- **Fundo de títulos do governo americano** (SGOV, BIL): a parte do dividendo que o fundo declara como juros é isenta (§ 871(k)(1)). A corretora pode reter os 30% e devolver depois, ou nem reter. O dono recebe o SGOV com 30% a menos (26/12/2026), como a estimativa.
- **Empresa de outro país negociada nos EUA:** vale a regra do país dela.
- **Corretora que reteve outro valor:** vale o informe. Lançar o valor recebido substitui a estimativa.

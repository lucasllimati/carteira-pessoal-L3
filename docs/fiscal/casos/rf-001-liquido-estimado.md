# rf-001: líquido estimado da renda fixa (IR regressivo, IOF e letras de crédito)

- Fontes (conferidas no Planalto em 2026-12-19):
  - [Lei 11.033/2004](https://www.planalto.gov.br/ccivil_03/_ato2004-2006/2004/lei/l11033.htm):
    - art. 1º, I a IV: 22,5% até 180 dias, 20% de 181 a 360, 17,5% de 361 a 720, 15% acima de 720;
    - art. 1º, § 1º, II, "b": o prazo conta da data da aplicação;
    - art. 3º, II e IV: isenção de LCI, LCA, CRI e CRA para pessoa física.
  - [Lei 13.097/2015](https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2015/lei/l13097.htm), art. 90, I: isenção da LIG para pessoa física residente (conferida em 19/12/2026).
  - [Decreto 6.306/2007](https://www.planalto.gov.br/ccivil_03/_ato2007-2010/2007/decreto/d6306compilado.htm), art. 32 e tabela anexa: IOF no resgate antes de 30 dias, limitado a um percentual do rendimento (96% no 1º dia, até 3% no 29º; zero do 30º dia em diante). O art. 32, § 2º, V e VI, põe alíquota zero em LCA, CRA e CRI.
  - [Lei 15.588/2026](https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2026/lei/L15588.htm):
    - art. 36: 5% de IR na fonte sobre o rendimento de LCI, CRI, LCA, CRA e LIG de pessoa física;
    - art. 40, IV: vale a partir de 1º/1/2027;
    - art. 38: títulos emitidos **e** integralizados até 31/12/2026 seguem as regras anteriores, mesmo vendidos depois no mercado secundário. Integralizado a partir de 2027 já segue a regra nova.
- Decisão do dono (2026-12-19): mostrar o líquido estimado ao lado do bruto (ADR 0027).
- Vigência: tabela regressiva desde 1º/1/2005; IOF da tabela anexa desde 1º/1/2008; 5% desde 1º/1/2027. A regra é escolhida pela data do resgate; sem regra na data, não há líquido.
- Testes:
  - `apps/api/tests/domain/tax/test_fixed_income_tax.py`;
  - `apps/api/tests/domain/test_holdings.py` (`cost_lots`);
  - `apps/api/tests/application/test_fixed_income_net.py`;
  - `apps/api/tests/api/test_fixed_income_routes.py::test_net_estimate_follows_the_tax_regime`;
  - `apps/web/src/components/net-estimate.test.tsx`.

## Regras do cálculo

- **Tributação informada no cadastro:**
  - tabela regressiva (CDB, RDB, LC, debênture comum);
  - isento (LCI, LCA, CRI ou CRA emitido e integralizado até 31/12/2026, mesmo comprado depois no secundário);
  - lei nova (LCI, LCA, CRI, CRA ou LIG): cada aplicação até 31/12/2026 segue isenta e as de 2027 em diante pagam 5%.

  No Tesouro vale sempre a tabela regressiva. Sem tributação informada, não há líquido.

- **Resgate total simulado na data** (hoje ou no vencimento): rendimento = bruto na curva − custo aplicado (o mesmo custo do caso irpf-007, com o resgate parcial proporcional).
- **Prazo por aplicação:** cada aporte é um lote com a sua data. O rendimento é rateado entre os lotes pelo custo, e cada parte paga pelo prazo do seu lote, em dias corridos desde a aplicação.
- **IOF:** só na tabela regressiva, antes do IR (rendimento × percentual do dia; resgate no mesmo dia conta como o 1º dia, 96%). O IR incide sobre o rendimento menos o IOF.
- **Arredondamento:** IOF e IR em centavos, meio para o par, só no total. Nenhuma fonte conferida define o arredondamento; o banco pode arredondar por aplicação e dar alguns centavos de diferença.
- **Sem rendimento** (bruto abaixo do custo): nada de imposto.
- **Limites:**
  - o rateio pelo custo é conservador: põe parte do rendimento antigo na alíquota maior dos aportes recentes;
  - o IOF de LCI e LIG fica de fora: o decreto não lhes dá alíquota zero, mas a carência deles costuma passar de 30 dias (sem fonte conferida para a carência);
  - a renovação automática de título antigo depois de 2026 não está tratada na lei; o app a trata como aplicação nova, com 5% (dúvida 31);
  - investimento começado por um saldo informado: o lote nasce na data do saldo, com o rendimento antigo dentro do custo, então o prazo fica curto (alíquota maior) e o rendimento menor;
  - o resgate parcial reduz todas as aplicações na mesma proporção; o banco costuma resgatar por aplicação;
  - o líquido de hoje parte do valor na curva; no Tesouro, o resgate antecipado é pelo preço de mercado (o "valor de hoje pelo Tesouro"), e a taxa de custódia da B3 não entra.

## Entrada e esperado (sintéticos)

| Situação                                                     | Bruto       | Custo e prazo | IOF                       | IR                                       | Líquido     |
| ------------------------------------------------------------ | ----------- | ------------- | ------------------------- | ---------------------------------------- | ----------- |
| CDB, 363 dias                                                | R$ 1.100,00 | R$ 1.000,00   | R$ 0,00                   | R$ 17,50 (17,5%)                         | R$ 1.082,50 |
| CDB, 10 dias                                                 | R$ 1.010,00 | R$ 1.000,00   | R$ 6,60 (66%)             | R$ 0,76 ((10,00 − 6,60) × 22,5% = 0,765) | R$ 1.002,64 |
| CDB, dois aportes de R$ 1.000 (800 e 100 dias)               | R$ 2.200,00 | R$ 2.000,00   | R$ 0,00                   | R$ 37,50 (R$ 15,00 + R$ 22,50)           | R$ 2.162,50 |
| LCI emitida em 2026, resgate em 2027                         | R$ 1.100,00 | R$ 1.000,00   | R$ 0,00                   | R$ 0,00                                  | R$ 1.100,00 |
| LCA pela lei nova, aplicada em 2027                          | R$ 1.100,00 | R$ 1.000,00   | R$ 0,00                   | R$ 5,00 (5%)                             | R$ 1.095,00 |
| LCA pela lei nova: R$ 1.000 em 31/12/2026 e R$ 1.000 em 2027 | R$ 2.100,00 | R$ 2.000,00   | R$ 0,00                   | R$ 2,50 (5% sobre a metade de 2027)      | R$ 2.097,50 |
| CDB, R$ 1.000 com 100 dias e R$ 1.000 com 10 dias            | R$ 2.020,00 | R$ 2.000,00   | R$ 6,60 (só o de 10 dias) | R$ 3,02 (2,25 + 0,765)                   | R$ 2.010,38 |
| CDB no prejuízo                                              | R$ 900,00   | R$ 1.000,00   | R$ 0,00                   | R$ 0,00                                  | R$ 900,00   |

- IOF: 29º dia = 3% (R$ 0,30 sobre R$ 10); no mesmo dia, 96%.
- Fronteiras da tabela: 180 dias = 22,5%; 181 = 20%; 360 = 20%; 361 = 17,5%; 720 = 17,5%; 721 = 15%.
- Confira com um contador; regras podem mudar.

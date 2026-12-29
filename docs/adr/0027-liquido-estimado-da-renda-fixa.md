# 0027. Líquido estimado da renda fixa (IR regressivo, IOF e Lei 15.588/2026)

- **Status:** Aceito (completa o ADR 0020)
- **Data:** 2026-12-19
- **Decisores:** dono do projeto (pedido de 2026-12-19: "Sim, líquido estimado")

## Contexto

- O ADR 0020 mostra a projeção na curva só bruta. O IR ficou de fora até a regra fiscal ser
  conferida.
- Fontes conferidas em 2026-12-19 no Planalto:
  - Lei 11.033/2004, art. 1º (tabela regressiva, sem alteração nos incisos);
  - Decreto 6.306/2007, art. 32 e tabela anexa (IOF antes de 30 dias);
  - Lei 15.588/2026, publicada em 16/12/2026. Ela cria IR de 5% na fonte para LCI, LCA, CRI, CRA e LIG emitidos a partir de 2027 (art. 36 e art. 40, IV). Os emitidos e integralizados até 31/12/2026 continuam com a regra anterior (art. 38).
- O cadastro não guardava o tipo do título, então não dava para saber se ele é isento.

## Decisão

- **Tributação opcional no cadastro** (`holdings.tax_regime`, migração 0054):
  - `regressive`: CDB, RDB, LC ou debênture comum;
  - `exempt`: LCI, LCA, CRI ou CRA emitido e integralizado até 31/12/2026 (mesmo comprado depois no secundário);
  - `flat` (lei nova: LCI, LCA, CRI, CRA ou LIG): cada aplicação até 31/12/2026 segue isenta (art. 38) e as de 2027 em diante pagam 5%.

  Vale só para renda fixa e Tesouro em reais. No Tesouro vale sempre a tabela regressiva, mesmo sem informar.

- **Líquido estimado** (`domain/tax/fixed_income.py::net_estimate`) ao lado do bruto, hoje e no vencimento. É o IOF e o IR que seriam retidos num resgate total na data:
  - cada aplicação conta o prazo da própria data (`domain/holdings.py::cost_lots`);
  - o rendimento é rateado entre as aplicações pelo custo;
  - o resgate parcial reduz o custo de forma proporcional (a mesma regra do valor aplicado, caso irpf-007);
  - o IOF vem antes do IR e só se aplica na tabela regressiva;
  - os arredondamentos são em centavos, meio para o par.
- As regras são versionadas pela data do resgate. Regra sem vigência naquela data não gera líquido (por exemplo, 5% antes de 2027).
- É só estimativa na tela, nunca DARF: o banco retém na fonte. O texto cita as leis e termina com "Confira com um contador; regras podem mudar."

## Alternativas consideradas

| Alternativa                                          | Por que não                                                                                                          |
| ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| Deduzir o tipo pelo nome ("LCI ...")                 | Frágil, e não diz a data de emissão, que decide entre isento e 5%.                                                   |
| Decidir isento ou 5% pela data da primeira aplicação | Um título emitido até 2026 e comprado depois no secundário continua isento (art. 38). A pessoa sabe; o app não sabe. |
| Prazo único pela primeira aplicação                  | Subestima o imposto dos aportes recentes.                                                                            |
| Calcular o líquido também no patrimônio e nas metas  | Mistura estimativa com o valor informado; fica só no detalhe, como o preço do Tesouro.                               |

## Consequências

- **Positivas:** a pessoa vê o que recebe de fato num resgate, com a regra nova das letras de crédito e sem adivinhação.
- **Negativas / custos:**
  - **Rateio pelo custo:** os aportes antigos renderam mais que os novos. Ratear o rendimento pelo custo põe parte do rendimento antigo na alíquota maior dos aportes recentes. O resultado é conservador, um líquido menor.
  - **IOF de LCI e LIG:** não entra na conta. O decreto não lhes dá alíquota zero, mas a carência deles costuma passar de 30 dias (dúvida 31, decidida em 19/12/2026, sem fonte para a carência: confira no informe).
  - **Lacuna da lei:** a renovação automática ou repactuação de títulos antigos depois de 2026 não está tratada na lei. Decisão (dúvida 31, 19/12/2026): renovação é aplicação nova e paga 5%, porque o art. 38 exige emissão **e** integralização até 31/12/2026; a pessoa cadastra a renovação como aplicação pela lei nova. A isenção da LIG antes de 2027 vem da Lei 13.097/2015, art. 90, I (conferida em 19/12/2026).
  - **Saldo de partida e resgate parcial:** um investimento começado por saldo informado tem o prazo contado do saldo. O resgate parcial reduz todas as aplicações na mesma proporção. O líquido do Tesouro parte da curva, não do preço de mercado, e não desconta a custódia.
- **Revisar quando:**
  - a Receita regulamentar a Lei 15.588 (IN);
  - houver retificação dos arts. 36 a 38;
  - a pessoa pedir o líquido no patrimônio.

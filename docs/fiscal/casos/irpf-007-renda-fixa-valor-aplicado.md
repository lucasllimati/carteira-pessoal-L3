# irpf-007: renda fixa e Tesouro pelo valor aplicado

- Fonte: [Lei 9.250/1995](https://www.planalto.gov.br/ccivil_03/leis/l9250.htm), art. 25: os bens são declarados pelo valor de aquisição. A lei não diz sozinha como tratar o rendimento já incorporado a uma aplicação; por isso a regra abaixo é uma decisão do dono, com aviso.
- Decisão do dono (2026-12-18, dúvida 11): para renda fixa e Tesouro, sugerir o **valor aplicado** em 31/12 (o custo do que ainda está investido, sem o rendimento), com o aviso de conferir no informe de rendimentos do banco, que pode trazer outro valor.
- Decisão do dono (2026-12-18, resgate parcial): abater o **custo proporcional** à parte do saldo que saiu, como os informes dos bancos costumam trazer.
- Vigência: sem data de corte; vale para qualquer ano-calendário.
- Fica de fora: fundos, cripto e saldo em conta seguem "use o valor do informe" (fora da dúvida 11). Renda fixa em outra moeda também fica sem valor, com o aviso de moeda estrangeira: o custo em reais pediria cada aporte pela PTAX.
- Testes:
  - `apps/api/tests/domain/test_holdings.py` (`invested_at`, marcados `fiscal`);
  - `apps/api/tests/application/test_irpf_invested_reason.py` (ressalvas do aviso);
  - `apps/api/tests/api/test_irpf_routes.py::test_fixed_income_suggests_the_invested_amount` (inclui renda fixa em dólar, sem valor).

## Regras do cálculo

- Aporte soma. Resgate parcial abate o custo proporcional: aplicado × saldo depois do resgate / saldo antes (no exemplo abaixo, R$ 1.000,00 × 800/1.100 = R$ 727,27). Vale também quando o saldo está abaixo do aplicado (perda): resgatar metade do saldo abate metade do custo.
- O resultado é arredondado em centavos (meio para o par) só no fim; as frações intermediárias ficam exatas.
- Limite: a proporção usa o último valor conhecido. Sem saldo informado antes do resgate, esse valor são só os aportes, e o resgate abate o valor cheio (aporte de R$ 1.000,00 e resgate de R$ 300,00 dão R$ 700,00, mesmo que o saldo real fosse R$ 1.100,00). Um resgate acima dos aportes zera o investimento, e um saldo informado depois vira valor de partida. Para o valor certo, informe o saldo antes de cada resgate; o aviso pede para conferir no informe do banco.
- O rendimento informado nos saldos não entra.
- O valor de partida (cadastro com "o saldo que tenho hoje", ou um saldo informado depois de o investimento zerar) conta como aplicado, com o rendimento de antes; o aviso diz isso.
- Resgate sem a aplicação lançada (extrato que começa no meio) não move o aplicado; o aviso de histórico incompleto aparece.
- Os dois avisos olham só até 31/12 do ano pedido: o que acontece depois não muda a declaração daquele ano (`domain/holdings.py::invested_caveats`, testes em `tests/application/test_irpf_invested_reason.py`).
- Investimento zerado (resgate total ou encerramento) volta a zero; um aporte depois começa do zero.
- Resgate maior que o aplicado com o investimento aberto: aporte de R$ 1.000,00, saldo de R$ 1.500,00 e resgate de R$ 1.200,00 deixam R$ 300,00 no investimento e R$ 200,00 de valor aplicado (R$ 1.000,00 × 300/1.500).

## Entrada (sintética)

| data       | movimento       | valor       |
| ---------- | --------------- | ----------- |
| 03/02/2025 | aporte (CDB)    | R$ 1.000,00 |
| 02/06/2025 | saldo informado | R$ 1.100,00 |
| 01/08/2025 | resgate         | R$ 300,00   |
| 02/03/2026 | aporte          | R$ 500,00   |

## Esperado

- Situação em 31/12/2024: R$ 0,00.
- Situação em 31/12/2025: **R$ 727,27** (R$ 1.000,00 × 800/1.100: o resgate de R$ 300,00 levou 300/1.100 do saldo e a mesma fração do custo; o rendimento não entra).
- Situação em 31/12/2026: R$ 1.227,27 (mais o aporte de R$ 500,00).
- O código continua como sugestão (04.02 para CDB e Tesouro, 04.03 para LCI, LCA, CRI e CRA).
- Confira com um contador; regras podem mudar.

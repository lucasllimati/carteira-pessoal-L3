# DARF mensal e IRPF anual

Validado em 20/11/2026. Implementado em `apps/api/src/carteira/domain/tax/` (`monthly.py`, `business_days.py`, `irpf.py`).

## DARF (renda variável BR)

- Código 6015, também para FII e Fiagro (Perguntão 2026, pergunta 730). **confirmado**
- Vencimento: último dia útil do mês seguinte ao da apuração (IN RFB 1.585/2015, art. 56, § 5º). O Perguntão 2026 (pergunta 745) conta do mês da **liquidação**; o app usa o do pregão (data igual ou anterior). Dúvidas 8 e 9: "dia útil" não é definido; datas oficiais na Agenda Tributária. **confirmado com decisão conservadora**
- Abaixo de R$ 10,00 não se paga: soma-se ao mesmo código nos meses seguintes até chegar a R$ 10 (Lei 9.430/1996, art. 68, § 1º). **confirmado**
- Atraso: multa de 0,33% ao dia, limitada a 20%, mais juros Selic (Lei 9.430/1996, art. 61). O app não calcula: o Sicalc calcula na emissão. **confirmado**
- O app mostra valor, código e vencimento; **não emite** a guia (Sicalc).

## IRPF: Bens e Direitos (tabela do programa IRPF 2026, ano-calendário 2025)

| Ativo | Grupo.Código | Status |
| --- | --- | --- |
| Ações no Brasil | 03.01 | confirmado |
| BDR | 04.04 | confirmado |
| FII | 07.03 | confirmado |
| Fiagro | 07.02 | confirmado |
| ETF de renda variável (BR) | 07.06 (o 07.09 saiu em 2025) | confirmado |
| ETF de renda fixa | 07.08 (usado para IMAB11, IRFM11, FIXA11, B5P211, DEBB11) | confirmado |
| Fundos com come-cotas | 07.01 (ações: 07.04; outros tipos têm código próprio) | confirmado |
| Tesouro Direto, CDB, RDB | 04.02 | confirmado |
| LCI, LCA, CRI, CRA | 04.03 | confirmado |
| Poupança | 04.01 | confirmado |
| Ações, ETFs e REITs no exterior | 03.01 com o país; custo em reais por compra, PTAX de venda do dia | decisão do dono (dúvida 10, caso exterior-002) |

- Situação em 31/12 pelo **custo de aquisição** (média ponderada, todas as corretoras), nunca pelo valor de mercado (Lei 9.250/1995, art. 25, § 2º; perguntas 719 e 720). **confirmado**
- Renda fixa e Tesouro: valor aplicado em 31/12 (custo, sem o rendimento; resgate parcial abate o custo proporcional), com aviso de conferir no informe; caso irpf-007, `domain/holdings.py::invested_at`. **decisão do dono** (dúvida 11)
- Descrição gerada: quantidade, ativo, custo médio e custo total em 31/12 (exterior: custo total em US$ e em R$ e o país, caso exterior-002). CNPJ e corretora ficam para a pessoa (o programa tem campo próprio para o CNPJ).

## IRPF: rendimentos (programa IRPF 2026)

| Rendimento | Ficha | Código | Status |
| --- | --- | --- | --- |
| Dividendos | Isentos | 09 | confirmado |
| Rendimentos de FII e Fiagro | Isentos | 99 (Outros) | confirmado (condições de isenção: dúvida 12) |
| Lucro em vendas de ações ≤ R$ 20 mil/mês | Isentos | 20 (ouro: 21) | confirmado |
| Bonificações em ações | Isentos | 18 | confirmado |
| JCP | Exclusivos | 10 (IRRF 15% em 2025; 17,5% desde 2026, LC 224/2025) | confirmado |
| Aluguel de ações (remuneração de quem emprestou) | Exclusivos | sem código: confira no informe da B3 (valor líquido; Lei 13.043/2014, art. 6º, até 2025; Lei 15.265/2025, art. 19, desde 2026; caso aluguel-001) | ficha confirmada pela B3; código em aberto (dúvida 23) |
| Ganho líquido tributado / prejuízo compensado | Exclusivos 05 / Isentos 22 | preenchidos pelo programa | confirmado |

- Renda variável: Demonstrativo mensal (ganhos, prejuízos, IR pago).
- Exterior: ficha de aplicações financeiras no exterior (Lei 14.754/2023), dúvida 1.
- Declaração de 2027: IN e programa ainda não publicados (IRPFM, dividendos), dúvida 2.

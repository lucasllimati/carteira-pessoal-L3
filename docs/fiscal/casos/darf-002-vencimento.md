# darf-002: Vencimento no último dia útil do mês seguinte

- Fonte: [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494), art. 56, § 5º ("mês subsequente ao da apuração"); [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), perguntas 730 e 745 (prazo contado da liquidação); feriados: Leis 662/1949, 6.802/1980 e 14.759/2023
- Vigência aplicável: atual. "Dia útil" não é definido pela RFB para DARF (dúvida 9); o app conta feriados nacionais e fechamentos bancários (carnaval, Sexta-feira Santa, Corpus Christi e 31/12, sem expediente ao público) como não úteis.
- Teste: `apps/api/tests/domain/tax/test_business_days.py`::test_last_business_day_skips_weekends_and_bank_closures

## Entrada

| mês de apuração | último dia do mês seguinte                   |
| --------------- | -------------------------------------------- |
| outubro/2026    | 30/11/2026 (segunda)                         |
| abril/2026      | 31/05/2026 (domingo)                         |
| janeiro/2028    | 29/02/2028 (terça de carnaval)               |
| fevereiro/2018  | 31/03/2018 (sábado; 30/03 Sexta-feira Santa) |
| abril/2018      | 31/05/2018 (Corpus Christi)                  |
| novembro/2026   | 31/12/2026 (sem expediente bancário)         |

## Cálculo

1. Recua do último dia do mês seguinte até um dia que não seja sábado, domingo, feriado nacional nem fechamento bancário.
2. O Perguntão (pergunta 745) conta do mês da liquidação; o app usa o mês do pregão, que dá a mesma data ou uma anterior (nunca sugere pagar atrasado). Dúvida 8.

## Esperado

- 30/11/2026; 29/05/2026; 25/02/2028; 29/03/2018; 30/05/2018; 30/12/2026. A tela manda conferir no Sicalc.

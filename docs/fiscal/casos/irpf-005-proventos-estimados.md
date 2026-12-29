# irpf-005: Provento estimado fica fora das linhas do IRPF

- Fonte: decisão do dono em 28/11/2026 (dúvida 20 e ADR 0011). A declaração usa o valor do informe de rendimentos da fonte pagadora ([Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 320, para o JCP); o estimado do anúncio da B3 não é esse valor.
- Vigência aplicável: todos os anos do relatório.
- Teste: `apps/api/tests/api/test_income_auto_routes.py`::test_estimates_stay_out_of_the_irpf_lines

## Entrada

| provento          | origem                                        | pagamento  | valor            |
| ----------------- | --------------------------------------------- | ---------- | ---------------- |
| JCP ITSA4         | estimado do anúncio da B3 (`origin = 'auto'`) | 02/03/2026 | R$ 20,00 líquido |
| rendimento HGLG11 | estimado do anúncio da B3                     | 16/11/2026 | R$ 35,10         |
| JCP ITSA4         | lançado à mão                                 | 04/05/2026 | R$ 7,00          |

## Cálculo

1. Provento estimado (`origin = 'auto'`) nunca entra nos códigos do IRPF nem no botão de copiar.
2. Ele aparece em "fora destas linhas" com o motivo "Estimado (anúncio da B3 ou histórico do Yahoo): declare o valor do informe de rendimentos da corretora".
3. Os proventos manuais e importados seguem o caso irpf-003.

## Esperado

- Exclusivos 10 (JCP): só ITSA4 R$ 7,00 (o manual).
- Isentos 99 (FII): vazio.
- Fora destas linhas: ITSA4 R$ 20,00 e HGLG11 R$ 35,10, os dois com o motivo de estimado.
- Importar o Excel de Movimentação troca o estimado pelo real, que então entra no código dele.

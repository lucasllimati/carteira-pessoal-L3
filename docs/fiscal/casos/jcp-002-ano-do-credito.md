# jcp-002: JCP pelo ano do crédito

- Fonte: [Perguntas e Respostas IRPF 2026](https://www.gov.br/receitafederal/pt-br/centrais-de-conteudo/publicacoes/perguntas-e-respostas/dirpf/p-r-irpf-2026-v1-00-2026-04-23.pdf), pergunta 320: o JCP é tributado na data do pagamento ou do crédito, o que vier primeiro.
- Decisão do dono (2026-12-18, dúvida 18): a data de aprovação do anúncio público da B3 faz as vezes do crédito. Ela é guardada a cada busca de proventos na B3 (`jcp_approvals`, por pessoa) e continua guardada depois do pagamento; só conta quando vem no mesmo dia ou antes dele. Sem a data (JCP lançado à mão sem busca, ou anúncio sem aprovação), vale o pagamento, com o aviso de conferir no informe.
- Decisão do dono (2026-12-18, dúvida 30): o JCP creditado num ano e pago no seguinte entra como **lembrete sem código** na lista "para declarar conferindo o valor" do ano do crédito, com o valor a receber em 31/12 (o líquido lançado). As fontes conferidas não dizem se ele vai também em Bens e Direitos; o app não inventa código.
- Vigência: sem data de corte.
- Testes:
  - `apps/api/tests/domain/tax/test_irpf.py::test_jcp_goes_by_the_credit_day_when_the_approval_is_known`;
  - `apps/api/tests/api/test_income_auto_routes.py::test_jcp_goes_to_the_year_of_the_b3_approval` (inclui o lembrete do valor a receber, outra pessoa sem a busca e a exportação);
  - `apps/api/tests/application/test_irpf_jcp_receivable.py` (lembrete da dúvida 30);
  - `apps/web/src/app/imposto/pending-card.test.tsx` (valor a receber para copiar).

## Entrada (sintética)

| fato                                         | data       |
| -------------------------------------------- | ---------- |
| Anúncio da B3 de JCP do ITSA4: aprovação     | 20/12/2025 |
| Data com                                     | 22/12/2025 |
| Pagamento (lançado à mão, R$ 15,00 líquidos) | 15/01/2026 |

## Esperado

- IRPF de 2025: JCP do ITSA4 de R$ 15,00 em Rendimentos sujeitos à tributação exclusiva, código 10.
- IRPF de 2026: o JCP não entra; a tela lista "JCP em ano diferente do pagamento" com as duas datas e "Entra em 2025, não neste ano".
- No histórico da ficha por ativo, o provento conta em 2025.
- Aprovação depois do pagamento (anúncio corrigido ou dado estranho) é ignorada: fica o pagamento.
- Dois JCPs do mesmo ativo pagos no mesmo dia: se as aprovações caem no mesmo ano, vale a mais antiga; em anos diferentes não dá para saber qual é qual, nada é guardado e vale o pagamento (`domain/income_auto.py::jcp_approvals`, teste `test_one_approval_per_jcp_payment`).
- Só os ativos da carteira em que a busca foi feita têm a data guardada.
- Se a busca seguinte trouxer o anúncio sem aprovação válida (sem data, depois do pagamento ou ambígua), a data guardada é apagada e vale o pagamento.
- O JCP estimado (do anúncio, fora das linhas) também muda de ano pelo crédito e aparece em "Fora destas linhas" do ano da aprovação.
- Limite: dois JCPs do mesmo ativo pagos no mesmo dia dividem uma só data (a chave é ativo e pagamento).
- IRPF de 2025, "para declarar conferindo o valor": ITSA4 com "A receber em 31/12/2025" de R$ 15,00, sem código provável, e o aviso de conferir com um contador (dúvida 30). No IRPF de 2026 não há lembrete: em 31/12/2026 o JCP já foi pago.
- Outra pessoa com o mesmo lançamento, mas sem ter buscado na B3, continua pelo pagamento.
- Confira com um contador; regras podem mudar.

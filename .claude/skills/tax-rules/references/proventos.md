# Proventos

Status: `confirmar` em todas as linhas, menos as marcadas como confirmadas (com a data).

| Tipo | Tratamento para PF | Observação | Status |
| --- | --- | --- | --- |
| Dividendos (empresas BR) | Isentos (Lei 9.249/1995, art. 10) | Lei 15.270/2025 (Lei 9.250/1995, arts. 6º-A e 16-A): desde 2026, 10% retidos sobre o total quando a mesma empresa paga mais de R$ 50 mil no mês (fora lucros até 2025 aprovados até 31/12/2025); IRPFM acima de R$ 600 mil no ano, com ganhos em bolsa na base. O app só avisa (caso altas-rendas-001) | confirmado em 2026-12-19 |
| JCP | Retido na fonte, tributação exclusiva: 15% até 31/12/2025; **17,5% desde 1º/1/2026** (Lei 9.249/1995, art. 9º, § 2º, na redação da LC 224/2025; Decreto 12.808/2025) | Estimativa conservadora na virada: a maior alíquota entre a da aprovação e a do pagamento (dúvida 20, decidida pelo dono em 28/11/2026); regra `JCP_WITHHOLDING`; caso `jcp-001`. Valor bruto e líquido guardados nos estimados, que ficam fora das linhas do IRPF (caso `irpf-005`). No IRPF, o JCP vai pelo ano do crédito (aprovação da B3, guardada em `jcp_approvals`) quando houver; senão, pelo pagamento (Perguntão 2026, pergunta 320; decisão do dono, dúvida 18; caso `jcp-002`). O JCP creditado e ainda não pago em 31/12 aparece como lembrete sem código, com o valor a receber (dúvida 30) | **alíquotas confirmadas em 24/11/2026**; regra da virada: decisão conservadora do dono em 28/11/2026; ano do crédito no IRPF: decisão do dono em 18/12/2026 (dúvida 18) |
| Rendimentos de FII/Fiagro | Isentos sob condições (cotas negociadas em bolsa, nº mínimo de cotistas, participação do cotista < limite) | Condições alteradas pela Lei 14.754/2023 | confirmar |
| Amortização de FII | A parte que o comunicado do fundo chama de devolução de capital reduz o custo (PM); o resto é rendimento | Nenhuma norma traz a conta para FII (Lei 8.668/1993 e IN 1.585, arts. 35 a 40). O valor é digitado pela pessoa e não passa do custo; caso `fii-003` | decisão do dono em 25/12/2026 (dúvida 35) |
| Dividendos de BDR | Tributáveis (carnê-leão mensal ou regra vigente) |  | confirmar |
| Dividendos exterior (stocks/REITs/ETFs) | Lei 14.754/2023, apuração anual 15%, crédito do imposto retido lá fora | Ver `exterior.md` (caso exterior-001) | confirmado |
| Rendimento de Tesouro/renda fixa | Ver `renda-fixa-fundos.md` | Cupom de juros de NTN-B com IR na fonte | confirmar |

## Dados a guardar por provento
- Ativo, tipo, data-com, data de pagamento, quantidade elegível, valor por cota, bruto, IR retido, líquido, moeda, status (`announced` / `paid`).
- Quantidade elegível = posição no fechamento da data-com (calculada do ledger).

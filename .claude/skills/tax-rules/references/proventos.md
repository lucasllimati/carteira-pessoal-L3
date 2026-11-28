# Proventos

Status: `confirmar` em todas as linhas, menos as marcadas como confirmadas (com a data).

| Tipo | Tratamento para PF | Observação | Status |
|---|---|---|---|
| Dividendos (empresas BR) | Isentos (Lei 9.249/1995, art. 10) | Verificar a tributação de dividendos elevados introduzida pela reforma do IR da renda (lei de 2025, vigência 2026) e o imposto mínimo para altas rendas | confirmar |
| JCP | Retido na fonte, tributação exclusiva: 15% até 31/12/2025; **17,5% desde 1º/1/2026** (Lei 9.249/1995, art. 9º, § 2º, na redação da LC 224/2025; Decreto 12.808/2025) | Alíquota da data do crédito (dúvida 20); regra `JCP_WITHHOLDING`; caso `jcp-001`. Valor bruto e líquido guardados nos estimados | **confirmado em 24/11/2026** |
| Rendimentos de FII/Fiagro | Isentos sob condições (cotas negociadas em bolsa, nº mínimo de cotistas, participação do cotista < limite) | Condições alteradas pela Lei 14.754/2023 | confirmar |
| Amortização de FII | Não é rendimento: reduz o custo (PM) | | confirmar |
| Dividendos de BDR | Tributáveis (carnê-leão mensal ou regra vigente) | | confirmar |
| Dividendos exterior (stocks/REITs/ETFs) | Lei 14.754/2023, apuração anual 15%, crédito do imposto retido lá fora | Ver `exterior.md` | confirmar |
| Rendimento de Tesouro/renda fixa | Ver `renda-fixa-fundos.md` | Cupom de juros de NTN-B com IR na fonte | confirmar |

## Dados a guardar por provento
- Ativo, tipo, data-com, data de pagamento, quantidade elegível, valor por cota, bruto, IR retido, líquido, moeda, status (`announced` / `paid`).
- Quantidade elegível = posição no fechamento da data-com (calculada do ledger).

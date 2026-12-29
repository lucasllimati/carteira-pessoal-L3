# fii-003: amortização de fundo baixa o custo das cotas

- Fonte: não há norma que traga a conta para FII. A [Lei 8.668/1993](https://www.planalto.gov.br/ccivil_03/leis/l8668.htm), arts. 17 a 19, e a [IN RFB 1.585/2015](https://www.legisweb.com.br/legislacao/?id=302887), arts. 35 a 40, só tratam de lucro distribuído, venda e resgate. Para outros fundos fechados (IN 1.585, arts. 16, § 2º, 32, § 2º, e 33, § 2º), o imposto da amortização incide só sobre o que passa do custo de aquisição.
- Decisão (2026-12-25, dúvida 35): baixar do custo a parte que o **comunicado do fundo** chama de amortização ou devolução de capital, digitada pela pessoa. O app não divide o pagamento sozinho.
- Vigência: sem data de corte.
- Testes: `apps/api/tests/domain/test_fund_amortization.py` (marcados `fiscal`) e `apps/api/tests/api/test_amortization_routes.py`.

## Entrada (sintética)

| data                  | operação    | cotas | valor por cota |
| --------------------- | ----------- | ----- | -------------- |
| 02/03/2026            | compra      | 10    | R$ 100,00      |
| 13/03/2026 (data com) | amortização | 10    | R$ 8,50        |
| 16/03/2026            | venda       | 10    | R$ 95,00       |

## Esperado

- Depois da amortização: 10 cotas, custo de R$ 915,00 (R$ 1.000,00 − R$ 85,00), preço médio de R$ 91,50.
- Resultado da venda: R$ 950,00 − R$ 915,00 = **R$ 35,00**.
- Vale quem tinha a cota no fim da data com: as compras e vendas do dia entram antes.
- Devolução maior que o custo é recusada: o que passa pode ter imposto, e o app não o calcula.
- Confira com um contador; regras podem mudar.

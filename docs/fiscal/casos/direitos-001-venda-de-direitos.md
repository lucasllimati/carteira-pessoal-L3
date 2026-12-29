# direitos-001: venda de direito de subscrição paga 15%, sem isenção

- Fonte: [Solução de Consulta Cosit nº 166/2021](https://normas.receita.fazenda.gov.br/sijut2consulta/consulta.action?termoBusca=Solu%C3%A7%C3%A3o+de+Consulta+Cosit+166+2021) (DOU de 29/09/2021), que cita os arts. 56 a 59 da [IN RFB 1.585/2015](https://normas.receita.fazenda.gov.br/sijut2consulta/link.action?idAto=67494). A ementa diz que a venda em bolsa de direitos de preferência de cotas de FII e de ações não tem as isenções do art. 22 da Lei 9.250/1995 nem do art. 3º da Lei 11.033/2004 e paga 15% sobre o ganho líquido em renda variável.
- Vigência aplicável: entendimento sobre a Lei 11.033/2004 (desde 2005); publicado em 2021.
- Decisão do dono (dúvida 32, 20/12/2026): "imposto normal".
- Testes: `apps/api/tests/domain/test_subscription_rights.py` (custo), `apps/api/tests/domain/tax/test_tax_monthly.py`::test_selling_rights_pays_15_percent_and_never_uses_the_stock_exemption e `apps/api/tests/api/test_subscription_rights_routes.py`::test_selling_rights_enters_the_monthly_tax_at_15_percent.

## Entrada

| data       | operação | ativo                                     | valor        | resultado             |
| ---------- | -------- | ----------------------------------------- | ------------ | --------------------- |
| 05/08/2026 | venda    | ITSA4 (ação)                              | R$ 10.000,00 | resultado R$ 1.000,00 |
| 06/08/2026 | venda    | ABCB1 (direito comprado por R$ 12.000,00) | R$ 15.000,00 | resultado R$ 3.000,00 |

## Cálculo

1. As alienações de **ações** do mês somam R$ 10.000,00 (o direito não é ação e não entra no limite): mês isento para as ações, o ganho de R$ 1.000,00 sai da conta.
2. O direito vai para as operações comuns, sem isenção: 15% × R$ 3.000,00 = R$ 450,00.

3. IRRF estimado de 0,005% sobre todas as alienações do mês em bolsa, direitos incluídos (IN 1.585, art. 63): R$ 25.000,00 × 0,005% = R$ 1,25 (acima de R$ 1,00, não é dispensado).

## Esperado

- IR devido R$ 450,00; IRRF R$ 1,25; DARF R$ 448,75.
- Direito de cota de FII (HGLG12) também vai para as operações comuns e compensa prejuízo das ações (teste `test_rights_of_a_fii_quota_go_to_common_operations_and_offset_stock_losses`).

## Decisões do app (sem fonte que trate o ponto)

- **Custo:** zero para o direito recebido (nada foi pago por ele); o preço para o comprado; a venda baixa pelo custo médio do código. Compra sem preço no extrato marca o custo como a informar.
- **Grupo:** operações comuns, a 15%, junto com ações, ETFs e BDRs (compensa prejuízo com eles). Vale também para direitos de cotas de FII, como diz a ementa (não vai para o grupo dos FIIs, de 20%).
- **Limite de R$ 20 mil:** o valor vendido de direitos não soma ao limite das ações (a isenção é para "alienação de ações").
- **Custos:** o extrato não traz corretagem nem emolumentos da venda; o resultado usa o valor cheio (lado seguro: mais imposto).
- **Venda maior que o saldo** (extrato incompleto): o valor vendido conta inteiro, o custo é só o que havia, e a venda fica com o custo a informar.
- **Mesmo código em outra oferta:** zerado o saldo, o custo recomeça (os códigos de direito se repetem em ofertas de anos diferentes).
- **Exercício:** o custo do direito comprado e exercido sai do lote e não vai para o custo das cotas ou ações subscritas (lado seguro; sem fonte que trate o ponto).
- **Data:** a do extrato de Movimentação (liquidação), marcada como estimada, como as vendas do extrato.
- **Fora da apuração:** venda sem preço no extrato (aviso para informar o valor) e venda de **recibos** de subscrição (a fonte não trata deles; aparece na lista "fora da apuração" com o aviso; dúvida 32 segue aberta só para eles).

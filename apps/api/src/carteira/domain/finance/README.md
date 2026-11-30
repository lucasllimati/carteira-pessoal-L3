# carteira.domain.finance: Finanças do dia a dia (regras puras)

Contas, cartões e gastos (plano [2026-11-23-finance-hub](../../../../../../docs/plans/2026-11-23-finance-hub.md), ADR 0014). Sem I/O.

| Arquivo | Para que serve |
|---|---|
| `accounts.py` | `AccountKind` (corrente ou de pagamento, poupança, dinheiro) e `Institution` (Inter, Nubank, Bradesco, Itaú, Mercado Pago, Rico, XP, Amex, Porto Seguro, Caixa e outra). |
| `text.py` | `normalize(descrição)`: maiúsculo, sem acentos nem caractere invisível, espaços simples; só letras, números, espaço e `* . - / &`. Base das regras. |
| `cards.py` | Cartão de crédito (F2): `invoice_of` (fatura da compra: antes do dia do fechamento, a que fecha no mês; do dia em diante, a seguinte; vencimento no mesmo mês se o dia é maior que o do fechamento; dia que o mês não tem vira o último), `invoice_closing_on` (a fatura que vence num mês), `parse_installment` ("PARCELA 3/10", "PARC 03/10", "3/10", "3 DE 10"; até 48) e `project_installments` (as parcelas que faltam, mês a mês, a partir da última que chegou). |
| `categories.py` | `CategoryKind` (gasto, receita), `DEFAULT_CATEGORIES` (15 de gasto e 4 de receita, editáveis) e `fallback_name` (Outros / Outras receitas: para onde vai o que era de uma categoria apagada). |
| `rules.py` | `Rule` ("descrição contém X", opcionalmente numa conta e numa faixa de valor absoluto), `pick` (a mais específica: com conta, texto mais longo, mais recente) e `suggest_pattern` (o texto do "aplicar a parecidos": a descrição sem os números que mudam a cada lançamento). |
| `transfers.py` | `Movement` e `suggest_transfers`: o mesmo valor saindo de uma conta e entrando em outra em até 3 dias; cada lançamento num par só, com a data mais próxima. |

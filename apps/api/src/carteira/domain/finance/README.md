# carteira.domain.finance: Finanças do dia a dia (regras puras)

Contas, cartões e gastos (plano [2026-11-23-finance-hub](../../../../../../docs/plans/2026-11-23-finance-hub.md), ADR 0014). Sem I/O.

| Arquivo | Para que serve |
|---|---|
| `accounts.py` | `AccountKind` (corrente ou de pagamento, poupança, dinheiro) e `Institution` (Inter, Nubank, Bradesco, Itaú, Mercado Pago, Rico, XP, Amex, Porto Seguro, Caixa e outra). |
| `text.py` | `normalize(descrição)`: maiúsculo, sem acentos nem caractere invisível, espaços simples; só letras, números, espaço e `* . - / &`. Base das regras. |
| `cards.py` | Cartão de crédito (F2): `invoice_of` (fatura da compra: antes do dia do fechamento, a que fecha no mês; do dia em diante, a seguinte; vencimento no mesmo mês se o dia é maior que o do fechamento; dia que o mês não tem vira o último), `invoice_closing_on` (a fatura que vence num mês), `parse_installment` ("PARCELA 3/10", "PARC 03/10", "3/10", "3 DE 10"; até 48) e `project_installments` (as parcelas que faltam, mês a mês, a partir da última que chegou). `read_installment` lê só o fim do texto (linear) e diz se é explícita ("PARCELA", "PARC", "DE"); a projeção agrupa por texto e total, ignora estornos, usa o valor da última parcela, só projeta "3/10" sem a palavra com duas parcelas da compra e, com janela, calcula só as que caem nela. |
| `budget.py` | Orçamento e gasto (F3): `budget_for` (a exceção do mês vale no lugar do padrão), `status_of` (aviso a partir de 80%, estourado só acima de 100%) e `budget_lines` (orçado, gasto, quanto falta e % usado; estorno maior que o gasto conta como nada; gasto sem orçamento em linha à parte). |
| `categories.py` | `CategoryKind` (gasto, receita), `DEFAULT_CATEGORIES` (15 de gasto e 4 de receita, editáveis) e `fallback_name` (Outros / Outras receitas: para onde vai o que era de uma categoria apagada). |
| `rules.py` | `Rule` ("descrição contém X", opcionalmente numa conta e numa faixa de valor absoluto), `pick` (a mais específica: com conta, texto mais longo, mais recente) e `suggest_pattern` (o texto do "aplicar a parecidos": a descrição sem os números que mudam a cada lançamento). |
| `transfers.py` | `Movement` e `suggest_transfers`: o mesmo valor saindo de uma conta e entrando em outra em até 3 dias; cada lançamento num par só, com a data mais próxima. |

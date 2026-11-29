# carteira.domain.finance: Finanças do dia a dia (regras puras)

Contas, cartões e gastos (plano [2026-11-23-finance-hub](../../../../../../docs/plans/2026-11-23-finance-hub.md), ADR 0014). Sem I/O.

| Arquivo | Para que serve |
|---|---|
| `accounts.py` | `AccountKind` (corrente ou de pagamento, poupança, dinheiro) e `Institution` (Inter, Nubank, Bradesco, Itaú, Mercado Pago, Rico, XP, Amex, Porto Seguro, Caixa e outra). |
| `text.py` | `normalize(descrição)`: maiúsculo, sem acentos nem caractere invisível, espaços simples; só letras, números, espaço e `* . - / &`. Base das regras. |
| `categories.py` | `CategoryKind` (gasto, receita), `DEFAULT_CATEGORIES` (15 de gasto e 4 de receita, editáveis) e `fallback_name` (Outros / Outras receitas: para onde vai o que era de uma categoria apagada). |
| `rules.py` | `Rule` ("descrição contém X", opcionalmente numa conta e numa faixa de valor absoluto), `pick` (a mais específica: com conta, texto mais longo, mais recente) e `suggest_pattern` (o texto do "aplicar a parecidos": a descrição sem os números que mudam a cada lançamento). |
| `transfers.py` | `Movement` e `suggest_transfers`: o mesmo valor saindo de uma conta e entrando em outra em até 3 dias; cada lançamento num par só, com a data mais próxima. |

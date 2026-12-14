/**
 * Venda ou evento sem a compra anterior (o extrato da B3 começa no meio do histórico ou a
 * compra foi em outra corretora): acha o ativo na mensagem que a API devolve, para a tela
 * oferecer "Lançar a compra de X". As mensagens vêm do domínio:
 * - extrato: "Não entrou (ITSA4): …" (`application/imports.py`);
 * - CSV/Negociação: "Venda de ITSA4 maior que a posição em carteira." e "Desdobro ou
 *   grupamento de ITSA4 sem posição em carteira." (`domain/errors.py`).
 */
const TICKER = "([A-Z0-9][A-Z0-9.\\-]{0,11})";
const PATTERNS = [
  new RegExp(`^Não entrou \\(${TICKER}\\):`),
  new RegExp(`^Venda de ${TICKER} maior que a posição`),
  new RegExp(`^Desdobro ou grupamento de ${TICKER} sem posição`),
];

export function missingBuyTicker(message: string): string | null {
  for (const pattern of PATTERNS) {
    const match = pattern.exec(message);
    if (match) return match[1];
  }
  return null;
}

/** Abre "Compras e vendas" com o formulário de compra já com o ativo. */
export function missingBuyHref(ticker: string): string {
  return `/lancamentos?novo=1&ativo=${encodeURIComponent(ticker)}`;
}

/** O ativo vindo da URL, só se for um código válido (nada da URL vai cru para o formulário). */
export function tickerFromParam(value: string | null): string | null {
  if (value === null) return null;
  const ticker = value.trim().toUpperCase();
  return new RegExp(`^${TICKER}$`).test(ticker) ? ticker : null;
}

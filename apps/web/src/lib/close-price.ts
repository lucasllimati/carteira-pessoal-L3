/**
 * Sugestão do preço de fechamento no lançamento manual. O preço do dia dá consistência,
 * mas a pessoa pode ter comprado por outro valor: a sugestão só preenche o campo quando
 * ele está vazio ou ainda com a sugestão anterior; o que a pessoa digitou fica.
 */

const TICKER = /^[A-Z0-9][A-Z0-9.-]{0,11}$/;

/** Ticker e data prontos para buscar (data no formato do campo, AAAA-MM-DD, não futura). */
export function closeLookupReady(ticker: string, date: string, today: string): boolean {
  return (
    TICKER.test(ticker.trim().toUpperCase()) && /^\d{4}-\d{2}-\d{2}$/.test(date) && date <= today
  );
}

/**
 * O que pôr no campo de preço quando chega uma sugestão.
 * @param current o que está no campo agora
 * @param lastFilled o que a própria sugestão pôs da última vez ("" se nunca)
 * @param suggestion o fechamento, já no formato do campo ("10,50")
 * @returns o novo valor, ou `null` para não mexer (a pessoa digitou outro preço)
 */
export function autofillPrice(
  current: string,
  lastFilled: string,
  suggestion: string,
): string | null {
  const untouched = current.trim() === "" || current === lastFilled;
  return untouched && current !== suggestion ? suggestion : null;
}

import type { Position } from "./api";

/** Cotação mais velha que isso (fim de semana + feriado cabem folgados) vira aviso. */
export const QUOTE_STALE_AFTER_DAYS = 7;

const DAY_MS = 24 * 60 * 60 * 1000;

function daysBetween(fromIso: string, toIso: string): number {
  const from = Date.UTC(+fromIso.slice(0, 4), +fromIso.slice(5, 7) - 1, +fromIso.slice(8, 10));
  const to = Date.UTC(+toIso.slice(0, 4), +toIso.slice(5, 7) - 1, +toIso.slice(8, 10));
  return Math.round((to - from) / DAY_MS);
}

/** A cotação parou: compará-la com o teto ou o preço médio não diz nada de hoje. */
export function isStaleQuote(quoteAsOf: string | null, todayIso: string): boolean {
  return quoteAsOf !== null && daysBetween(quoteAsOf, todayIso) > QUOTE_STALE_AFTER_DAYS;
}

/**
 * Posições cuja última cotação tem mais de `QUOTE_STALE_AFTER_DAYS` dias: o valor de
 * mercado delas está parado. Sem cotação nenhuma não entra (outro aviso cobre).
 */
export function staleQuotes(positions: Position[], todayIso: string): Position[] {
  return positions.filter((position) => isStaleQuote(position.quote_as_of, todayIso));
}

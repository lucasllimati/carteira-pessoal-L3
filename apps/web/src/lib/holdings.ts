/**
 * Regras de exibição dos investimentos acompanhados pelo valor.
 *
 * O rendimento só aparece com o saldo informado; um saldo velho deixa o patrimônio,
 * a reserva e a comparação com o CDI desatualizados. Por isso o aviso.
 */
import type { Holding } from "./api";

/** Dias sem saldo informado a partir dos quais o investimento conta como desatualizado. */
export const STALE_AFTER_DAYS = 35;

const DAY_MS = 24 * 60 * 60 * 1000;

function daysBetween(fromIso: string, toIso: string): number {
  const from = Date.UTC(+fromIso.slice(0, 4), +fromIso.slice(5, 7) - 1, +fromIso.slice(8, 10));
  const to = Date.UTC(+toIso.slice(0, 4), +toIso.slice(5, 7) - 1, +toIso.slice(8, 10));
  return Math.round((to - from) / DAY_MS);
}

/** Investimentos abertos sem saldo informado, ou com o último há mais de 35 dias. */
export function staleHoldings(holdings: Holding[], todayIso: string): Holding[] {
  return holdings.filter(
    (holding) =>
      !holding.closed &&
      (holding.as_of === null || daysBetween(holding.as_of, todayIso) > STALE_AFTER_DAYS),
  );
}

/**
 * Revisão anual das premissas (metas e simulador: retorno esperado, inflação, aporte e
 * prazo). Com a data da última atualização, avisa quando ela passou de 12 meses; sem data
 * (hoje a API não traz nenhuma para metas nem para o simulador), avisa em janeiro. O "já
 * revisei" guarda só o ano no `localStorage` (preferência de interface, nunca dado da
 * conta), sempre em try/catch: armazenamento bloqueado não quebra a tela.
 */

export const ASSUMPTIONS_REVIEW_KEY = "carteira.assumptions-reviewed-year";

const MAX_MONTHS = 12;

const SAO_PAULO = new Intl.DateTimeFormat("en-US", {
  timeZone: "America/Sao_Paulo",
  year: "numeric",
  month: "numeric",
});

/** Ano e mês (1–12) do calendário de São Paulo, não do UTC. */
export function yearMonthInSaoPaulo(now: Date): { year: number; month: number } {
  const parts = SAO_PAULO.formatToParts(now);
  const pick = (type: string) => Number(parts.find((p) => p.type === type)?.value);
  return { year: pick("year"), month: pick("month") };
}

/** Passou de 12 meses desde `updated`? Exatamente 12 meses ainda não conta. */
function olderThanLimit(updated: Date, now: Date): boolean {
  const limit = new Date(updated.getTime());
  limit.setUTCMonth(limit.getUTCMonth() + MAX_MONTHS);
  return now.getTime() > limit.getTime();
}

export function assumptionsReviewDue({
  now,
  updatedAt,
  reviewedYear,
}: {
  now: Date;
  /** Data ISO da última atualização das premissas; `null` quando a API não traz. */
  updatedAt: string | null;
  /** Ano em que a pessoa marcou "já revisei"; `null` se nunca. */
  reviewedYear: number | null;
}): boolean {
  const { year, month } = yearMonthInSaoPaulo(now);
  if (reviewedYear !== null && reviewedYear >= year) return false;
  const updated = updatedAt === null ? null : new Date(updatedAt);
  if (updated !== null && !Number.isNaN(updated.getTime())) return olderThanLimit(updated, now);
  return month === 1;
}

export function readReviewedYear(storage?: Storage): number | null {
  try {
    const saved = (storage ?? globalThis.localStorage)?.getItem(ASSUMPTIONS_REVIEW_KEY);
    return saved && /^\d{4}$/.test(saved) ? Number(saved) : null;
  } catch {
    return null; // navegação privada ou armazenamento bloqueado
  }
}

export function saveReviewedYear(year: number, storage?: Storage) {
  try {
    (storage ?? globalThis.localStorage)?.setItem(ASSUMPTIONS_REVIEW_KEY, String(year));
  } catch {
    // sem armazenamento: o aviso some só nesta visita
  }
}

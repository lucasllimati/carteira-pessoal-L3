/**
 * Regras de exibição dos investimentos acompanhados pelo valor.
 *
 * O rendimento só aparece com o saldo informado; um saldo velho deixa o patrimônio,
 * a reserva e a comparação com o CDI desatualizados. Por isso o aviso.
 */
import type { Holding } from "./api";
import { sumMoney } from "./decimal";
import { formatDate } from "./format";
import { count } from "./plural";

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

/**
 * De quando é o total: "Saldo de 10/12/2026", "Saldos de 01/10/2026 a 10/12/2026" e quantos
 * entram só pelo valor aplicado, sem saldo informado. `null` sem investimento aberto.
 */
export function balanceDates(holdings: Pick<Holding, "as_of" | "closed">[]): string | null {
  const open = holdings.filter((h) => !h.closed);
  if (open.length === 0) return null;
  const days = open.flatMap((h) => (h.as_of === null ? [] : [h.as_of])).sort();
  const missing = open.length - days.length;
  if (days.length === 0) return "Pelo valor aplicado, sem saldo informado";
  const [first, last] = [days[0], days[days.length - 1]];
  const dates =
    first === last
      ? `Saldo de ${formatDate(first)}`
      : `Saldos de ${formatDate(first)} a ${formatDate(last)}`;
  return missing === 0 ? dates : `${dates}; ${count(missing, "outro")} pelo valor aplicado`;
}

export type NetToday = { net: string; informed: string; covered: number; total: number };

/**
 * Líquido estimado de hoje pela curva da taxa, já sem IOF e IR, somado nos investimentos abertos
 * que têm taxa e tributação, ao lado do saldo informado desses mesmos. Sem nenhum, `null`.
 */
export function netToday(holdings: Holding[]): NetToday | null {
  const open = holdings.filter((h) => !h.closed);
  const covered = open.flatMap((h) =>
    h.projection?.net_today ? [{ net: h.projection.net_today.net, informed: h.current_value }] : [],
  );
  if (covered.length === 0) return null;
  return {
    net: sumMoney(covered.map((c) => c.net)),
    informed: sumMoney(covered.map((c) => c.informed)),
    covered: covered.length,
    total: open.length,
  };
}

const KEPT_OUT =
  "Importar o extrato de novo não traz de volta o que veio dele; para isso, envie o arquivo em " +
  'Importar e use "Trazer de volta".';

/** Pergunta antes de excluir um movimento; o que veio do extrato fica lembrado. */
export function entryDeleteQuestion(imported: boolean): string {
  return imported ? `Excluir este movimento? ${KEPT_OUT}` : "Excluir este movimento?";
}

/** Pergunta antes de excluir o investimento inteiro. */
export function holdingDeleteQuestion(holding: Pick<Holding, "name" | "imported">): string {
  const question = `Excluir ${holding.name} e todos os movimentos?`;
  return holding.imported
    ? `${question} Os saldos que você informou se perdem. ${KEPT_OUT}`
    : `${question} Isto não pode ser desfeito.`;
}

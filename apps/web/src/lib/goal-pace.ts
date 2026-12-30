/**
 * Metas ligadas a um número do app: quanto ele é hoje, quanto muda por mês e quando a meta chega
 * nesse ritmo. O ritmo olha para trás, sem supor rendimento. Contas em centavos.
 */
import type {
  IncomeOverview,
  NetWorthPoint,
  Objective,
  Position,
  Snapshot,
  SpendingHistory,
} from "./api";
import { convertMoney, divideMoney, subtractMoney, sumMoney, toCents } from "./decimal";
import { shiftMonth } from "./finance";
import { positionValue } from "./weights";

const YEAR = 12;
/** Meses do gasto médio: poucos para reagir, bastantes para um mês fora da curva não mandar. */
const SPENDING = 3;
/** Mais longe que isso (50 anos) não é previsão, é palpite. */
const MAX_MONTHS = 600;
const ZERO = BigInt(0);

export type Followed = {
  /** `null`: falta um dado (cotação do dólar, categoria apagada). */
  current: string | null;
  /** Quanto anda por mês **em direção** à meta; `null` = pouco histórico. */
  perMonth: string | null;
  /** De quantos meses saiu o ritmo. */
  window: number;
  /** O alvo é um teto (gasto): chega quem desce. */
  limit: boolean;
  /** O que está sendo somado, para a tela dizer. */
  source: string;
};

/** O mês em que falta zero, andando `perMonth` por mês; `null` sem ritmo ou além de 50 anos. */
export function monthAtPace(missing: string, perMonth: string, month: string): string | null {
  const [left, step] = [toCents(missing), toCents(perMonth)];
  if (left <= ZERO) return month;
  if (step <= ZERO) return null;
  const needed = (left + step - BigInt(1)) / step;
  return needed > BigInt(MAX_MONTHS) ? null : shiftMonth(month, Number(needed));
}

const average = (values: string[]) => divideMoney(sumMoney(values), values.length);

/** Quanto a média mensal de proventos cresce por mês: uma janela contra a anterior. */
export function incomePace(
  months: IncomeOverview["months"],
  month: string,
): { perMonth: string; window: number } | null {
  const closed = months.filter((m) => m.month < month);
  const first = closed.reduce((min, m) => (m.month < min ? m.month : min), month);
  const window = first <= shiftMonth(month, -2 * YEAR) ? YEAR : YEAR / 2;
  if (first > shiftMonth(month, -2 * window)) return null;
  const between = (from: number, to: number) =>
    divideMoney(
      sumMoney([
        "0.00",
        ...closed
          .filter((m) => m.month >= shiftMonth(month, from) && m.month < shiftMonth(month, to))
          .map((m) => m.amount),
      ]),
      window,
    );
  const change = subtractMoney(between(-window, 0), between(-2 * window, -window));
  return { perMonth: divideMoney(change, window), window };
}

/** O valor de um ativo em reais, e quanto ele mudou por mês em um ano (aportes e preço). */
export function followAsset(
  ticker: string,
  positions: readonly Position[],
  yearAgo: readonly Snapshot[],
  rate: string | null,
): Followed {
  const position = positions.find((p) => p.ticker === ticker);
  const inReais = (value: string, currency: string) =>
    currency === "BRL" ? value : rate === null ? null : convertMoney(value, rate);
  const current = position ? inReais(positionValue(position), position.currency) : "0.00";
  const snapshot = yearAgo.find((s) => s.currency === (position?.currency ?? "BRL"));
  const old = snapshot?.assets.find((a) => a.ticker === ticker);
  const change = old ? subtractMoney(old.now.value, old.then.value) : null;
  const moved = change === null || !position ? null : inReais(change, position.currency);
  return {
    current,
    perMonth: moved === null ? null : divideMoney(moved, YEAR),
    window: YEAR,
    limit: false,
    source: `${ticker} na carteira em uso`,
  };
}

/** Tudo da tela Renda fixa e outros, pela mesma série mês a mês do patrimônio. */
export function followFixedIncome(points: readonly NetWorthPoint[], month: string): Followed {
  const closed = points.filter((p) => p.month < month).slice(-YEAR - 1);
  const months = closed.length - 1;
  return {
    current: points.at(-1)?.holdings ?? "0.00",
    perMonth:
      months < 1
        ? null
        : divideMoney(subtractMoney(closed[months].holdings, closed[0].holdings), months),
    window: Math.max(months, 0),
    limit: false,
    source: "tudo de Renda fixa e outros",
  };
}

/** O gasto médio dos 3 últimos meses fechados; o ritmo é a queda contra os 3 anteriores. */
export function followSpending(
  categoryId: string | null,
  history: SpendingHistory,
  month: string,
): Followed {
  const closed = history.months.filter((m) => m < month).length;
  const row = history.rows.find((r) => r.category_id === categoryId);
  const values = row?.values ?? history.months.map(() => "0.00");
  const window = (end: number) => values.slice(end - SPENDING, end);
  const now = closed < SPENDING ? null : average(window(closed));
  const before = closed < 2 * SPENDING ? null : average(window(closed - SPENDING));
  return {
    current: categoryId === null ? null : now,
    perMonth:
      now === null || before === null ? null : divideMoney(subtractMoney(before, now), SPENDING),
    window: SPENDING,
    limit: true,
    source:
      categoryId === null
        ? "a categoria foi apagada: escolha outra em Editar"
        : `média por mês dos últimos ${SPENDING} meses fechados`,
  };
}

/** O que as metas pedem carregar, para a tela não buscar o que nenhuma usa. */
export const needs = (objectives: readonly Objective[]) => ({
  asset: objectives.some((o) => o.follows === "asset"),
  fixedIncome: objectives.some((o) => o.follows === "fixed_income"),
  spending: objectives.some((o) => o.follows === "spending"),
});

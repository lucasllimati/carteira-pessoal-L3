/**
 * "Histórico mês a mês" dos proventos: uma linha por ano, ativo, classe ou tipo, com total,
 * média por mês e os destaques. Tudo na moeda da tela e em centavos.
 */
import type { IncomeAnnounced, IncomeKind, IncomeOutlookAsset, IncomeOutlookMonth } from "./api";
import { divideMoney, fromCents, percentOf, toCents } from "./decimal";
import { NOTHING, projectedPart, type ProjectionMode } from "./income-projection";

export type HistoryScope = "received" | "forecast" | "all";
export type HistoryBy = "year" | "ticker" | "class" | "kind";

export type HistoryPayment = {
  day: string;
  /** Já junto do principal: KNRI13 conta em KNRI11. */
  ticker: string;
  kind: IncomeKind;
  classKey: string;
  amount: string;
  /** Por cota, líquido e em cotas de hoje; nulo sem as cotas ou num recibo do grupo. */
  perUnit?: string | null;
};

/** O que um ativo ainda deve pagar num mês, além do que já é certo (esse vem nos pagamentos). */
export type HistoryProjection = {
  month: string;
  ticker: string;
  classKey: string;
  amount: string;
  /** Fora do padrão: aparece, mas não soma. */
  eventual: string;
  asset: IncomeOutlookAsset;
};

export type HistoryFilters = {
  scope: HistoryScope;
  by: HistoryBy;
  /** Ano das colunas de meses; "all" põe um ano por coluna. Sem efeito em `by: "year"`. */
  year: string;
  ticker: string | null;
  classKey: string | null;
  kind: IncomeKind | null;
};

export type HistoryCell = {
  amount: string;
  /** Quanto do valor ainda não caiu. */
  forecast: string;
  payments: HistoryPayment[];
  /** Parte projetada, aberta por ativo em `projections`. */
  expected: string;
  /** Eventuais do mês, fora do valor. */
  eventual: string;
  projections: HistoryProjection[];
};
export type HistoryRow = {
  key: string;
  cells: (HistoryCell | null)[];
  total: string;
  forecast: string;
  /** Só do que já caiu, nos meses fechados; `null` sem mês fechado. */
  average: string | null;
  /** Parte do total da tabela, "12.3". */
  share: string | null;
};
export type HistoryTable = {
  columns: string[];
  rows: HistoryRow[];
  footer: HistoryRow;
  /** Média de cada mês do ano entre os anos (só com uma linha por ano). */
  monthAverages: (string | null)[] | null;
  stats: HistoryStats | null;
};
export type HistoryStats = {
  best: { month: string; amount: string };
  /** Mês do ano ("01" a "12") que mais e menos paga em média; `null` com menos de um ano. */
  strongest: { month: string; amount: string } | null;
  weakest: { month: string; amount: string } | null;
  closedMonths: number;
  withoutIncome: number;
};

export const MONTH_KEYS = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, "0"));
const ZERO = BigInt(0);

/** Os anúncios da B3 com valor viram pagamentos a receber. */
export function announcedPayments(
  items: readonly IncomeAnnounced[],
  mainOf: (ticker: string) => string,
  classOf: (ticker: string) => string,
): HistoryPayment[] {
  return items.flatMap((item) => {
    if (item.amount === null) return [];
    const ticker = mainOf(item.ticker);
    return {
      day: item.pay_date,
      ticker,
      kind: item.kind,
      classKey: classOf(ticker),
      amount: item.amount,
    };
  });
}

/** A projeção de cada ativo e mês, no ritmo escolhido. */
export function projectedIncome(
  outlook: readonly IncomeOutlookMonth[],
  mode: ProjectionMode,
  mainOf: (ticker: string) => string,
  classOf: (ticker: string) => string,
): HistoryProjection[] {
  return outlook.flatMap(({ month, assets }) =>
    assets.flatMap((asset) => {
      const amount = projectedPart(asset, mode);
      if (amount === NOTHING && asset.eventual === NOTHING) return [];
      const ticker = mainOf(asset.ticker);
      return { month, ticker, classKey: classOf(ticker), amount, eventual: asset.eventual, asset };
    }),
  );
}

/** Meses de `from` a `to`, inclusive (AAAA-MM). */
function monthsBetween(from: string, to: string): string[] {
  const found: string[] = [];
  let [year, month] = from.split("-").map(Number);
  while (`${year}-${String(month).padStart(2, "0")}` <= to) {
    found.push(`${year}-${String(month).padStart(2, "0")}`);
    [year, month] = month === 12 ? [year + 1, 1] : [year, month + 1];
  }
  return found;
}

const rowKey: Record<HistoryBy, (p: HistoryPayment) => string> = {
  year: (p) => p.day.slice(0, 4),
  ticker: (p) => p.ticker,
  class: (p) => p.classKey,
  kind: (p) => p.kind,
};

type Sum = {
  received: bigint;
  upcoming: bigint;
  expected: bigint;
  eventual: bigint;
  payments: HistoryPayment[];
  projections: HistoryProjection[];
};
const empty = (): Sum => ({
  received: ZERO,
  upcoming: ZERO,
  expected: ZERO,
  eventual: ZERO,
  payments: [],
  projections: [],
});

export function incomeHistory(
  payments: readonly HistoryPayment[],
  projections: readonly HistoryProjection[],
  filters: HistoryFilters,
  today: string,
): HistoryTable {
  const { scope, by } = filters;
  const wanted = payments.filter(
    (p) =>
      (filters.ticker === null || p.ticker === filters.ticker) &&
      (filters.classKey === null || p.classKey === filters.classKey) &&
      (filters.kind === null || p.kind === filters.kind),
  );
  const byMonths = by === "year" || filters.year !== "all";
  const inScope = (day: string) =>
    scope === "all" || (scope === "received" ? day <= today : day > today);
  const shown = wanted.filter(
    (p) => inScope(p.day) && (by === "year" || !byMonths || p.day.slice(0, 4) === filters.year),
  );

  const sums = new Map<string, Map<string, Sum>>();
  const sumOf = (row: string, column: string) => {
    const cells = sums.get(row) ?? new Map<string, Sum>();
    sums.set(row, cells);
    const cell = cells.get(column) ?? empty();
    cells.set(column, cell);
    return cell;
  };
  for (const p of shown) {
    const cell = sumOf(rowKey[by](p), byMonths ? p.day.slice(5, 7) : p.day.slice(0, 4));
    if (p.day <= today) cell.received += toCents(p.amount);
    else cell.upcoming += toCents(p.amount);
    cell.payments.push(p);
  }
  // A projeção junta dividendo e JCP: não dá para separar por tipo.
  if (scope !== "received" && by !== "kind" && filters.kind === null) {
    for (const p of projections) {
      const year = p.month.slice(0, 4);
      if (
        (filters.ticker !== null && p.ticker !== filters.ticker) ||
        (filters.classKey !== null && p.classKey !== filters.classKey) ||
        (by !== "year" && byMonths && year !== filters.year)
      ) {
        continue;
      }
      const row = by === "year" ? year : by === "ticker" ? p.ticker : p.classKey;
      const cell = sumOf(row, byMonths ? p.month.slice(5, 7) : year);
      cell.expected += toCents(p.amount);
      cell.eventual += toCents(p.eventual);
      cell.projections.push(p);
    }
  }

  // Os meses fechados desde o primeiro provento do filtro: é por eles que a média divide.
  const past = wanted.filter((p) => p.day <= today);
  const first = past.reduce<string | null>(
    (min, p) => (min === null || p.day < min ? p.day : min),
    null,
  );
  const current = today.slice(0, 7);
  const closed = first ? monthsBetween(first.slice(0, 7), current).slice(0, -1) : [];
  const closedSet = new Set(closed);
  const average = (rows: readonly HistoryPayment[], months: readonly string[]) => {
    if (months.length === 0) return null;
    const inside = new Set(months);
    const total = rows.reduce(
      (sum, p) => (inside.has(p.day.slice(0, 7)) && p.day <= today ? sum + toCents(p.amount) : sum),
      ZERO,
    );
    return divideMoney(fromCents(total), months.length);
  };
  const averageOf = (key: string | null) => {
    if (scope === "forecast") return null;
    const rows = key === null ? wanted : wanted.filter((p) => rowKey[by](p) === key);
    const year = by === "year" ? key : byMonths ? filters.year : null;
    return average(rows, year === null ? closed : closed.filter((m) => m.startsWith(year)));
  };

  const columns = byMonths
    ? MONTH_KEYS
    : [...new Set([...sums.values()].flatMap((cells) => [...cells.keys()]))].sort();
  const amountOf = (s: Sum) => s.received + s.upcoming + s.expected;
  const row = (key: string, cells: Map<string, Sum>, whole: bigint, avg: string | null) => {
    const all = [...cells.values()];
    const total = all.reduce((sum, c) => sum + amountOf(c), ZERO);
    const forecast = all.reduce((sum, c) => sum + c.upcoming + c.expected, ZERO);
    return {
      key,
      cells: columns.map((column) => {
        const cell = cells.get(column);
        if (!cell || amountOf(cell) + cell.eventual === ZERO) return null;
        return {
          amount: fromCents(amountOf(cell)),
          forecast: fromCents(cell.upcoming + cell.expected),
          expected: fromCents(cell.expected),
          eventual: fromCents(cell.eventual),
          payments: cell.payments,
          projections: cell.projections,
        };
      }),
      total: fromCents(total),
      forecast: fromCents(forecast),
      average: avg,
      share: whole > ZERO ? percentOf(fromCents(total), fromCents(whole)) : null,
    };
  };

  const together = new Map<string, Sum>();
  for (const cells of sums.values()) {
    for (const [column, cell] of cells) {
      const sum = together.get(column) ?? empty();
      sum.received += cell.received;
      sum.upcoming += cell.upcoming;
      sum.expected += cell.expected;
      sum.eventual += cell.eventual;
      sum.payments.push(...cell.payments);
      sum.projections.push(...cell.projections);
      together.set(column, sum);
    }
  }
  const whole = [...together.values()].reduce((sum, c) => sum + amountOf(c), ZERO);
  const rows = [...sums].map(([key, cells]) => row(key, cells, whole, averageOf(key)));
  rows.sort((a, b) => {
    if (by === "year") return b.key.localeCompare(a.key);
    const diff = toCents(b.total) - toCents(a.total);
    return diff > ZERO ? 1 : diff < ZERO ? -1 : a.key.localeCompare(b.key);
  });

  const received = new Map<string, bigint>();
  for (const p of past) {
    const month = p.day.slice(0, 7);
    received.set(month, (received.get(month) ?? ZERO) + toCents(p.amount));
  }
  const monthAverages = MONTH_KEYS.map((key) => {
    const same = closed.filter((month) => month.endsWith(`-${key}`));
    if (same.length === 0) return null;
    const total = same.reduce((sum, month) => sum + (received.get(month) ?? ZERO), ZERO);
    return divideMoney(fromCents(total), same.length);
  });
  return {
    columns,
    rows,
    footer: row("total", together, whole, averageOf(null)),
    monthAverages: by === "year" && scope !== "forecast" ? monthAverages : null,
    stats: scope === "forecast" ? null : historyStats(received, closedSet, monthAverages),
  };
}

function historyStats(
  received: ReadonlyMap<string, bigint>,
  closed: ReadonlySet<string>,
  monthAverages: readonly (string | null)[],
): HistoryStats | null {
  const paid = [...received].sort(([, a], [, b]) => (a < b ? 1 : a > b ? -1 : 0));
  if (paid.length === 0) return null;
  const known = monthAverages.flatMap((amount, i) =>
    amount === null ? [] : { month: MONTH_KEYS[i], amount },
  );
  const ranked =
    known.length === 12
      ? [...known].sort((a, b) => Number(toCents(b.amount) - toCents(a.amount)))
      : [];
  return {
    best: { month: paid[0][0], amount: fromCents(paid[0][1]) },
    strongest: ranked[0] ?? null,
    weakest: ranked.at(-1) ?? null,
    closedMonths: closed.size,
    withoutIncome: [...closed].filter((month) => !received.has(month)).length,
  };
}

export type MonthChange = {
  month: string;
  amount: string;
  /** Mesmo mês do ano anterior; `null` antes do primeiro provento. */
  yearBefore: string | null;
  /** Variação em %, "12.34"; `null` sem base (nada antes) ou no mês em curso. */
  fromPrevious: string | null;
  fromYearBefore: string | null;
  open: boolean;
};
export type Evolution = {
  months: MonthChange[];
  /** O último mês fechado. */
  latest: MonthChange | null;
  /** 12 meses fechados contra os 12 anteriores; `null` sem 24 meses de história. */
  twelve: { now: string; before: string; change: string | null } | null;
};

const shiftMonth = (month: string, by: number) => {
  const index = Number(month.slice(0, 4)) * 12 + Number(month.slice(5, 7)) - 1 + by;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
};
const changeOf = (now: bigint, before: bigint) =>
  before > ZERO ? percentOf(fromCents(now - before), fromCents(before), 2) : null;

/** O recebido de cada um dos últimos 12 meses fechados e do atual, contra antes. */
export function incomeEvolution(payments: readonly HistoryPayment[], today: string): Evolution {
  const received = new Map<string, bigint>();
  let first: string | null = null;
  for (const p of payments) {
    if (p.day > today) continue;
    const month = p.day.slice(0, 7);
    received.set(month, (received.get(month) ?? ZERO) + toCents(p.amount));
    if (first === null || month < first) first = month;
  }
  const current = today.slice(0, 7);
  const start = first;
  if (start === null) return { months: [], latest: null, twelve: null };
  const of = (month: string) => received.get(month) ?? ZERO;
  const months = Array.from({ length: 13 }, (_, i) => shiftMonth(current, i - 12))
    .filter((month) => month >= start)
    .map((month) => {
      const before = shiftMonth(month, -12);
      const open = month === current;
      return {
        month,
        amount: fromCents(of(month)),
        yearBefore: before >= start ? fromCents(of(before)) : null,
        fromPrevious: open ? null : changeOf(of(month), of(shiftMonth(month, -1))),
        fromYearBefore: open ? null : changeOf(of(month), of(before)),
        open,
      };
    });
  const sumFrom = (from: number) =>
    Array.from({ length: 12 }, (_, i) => of(shiftMonth(current, from + i))).reduce(
      (a, b) => a + b,
      ZERO,
    );
  const [now, before] = [sumFrom(-12), sumFrom(-24)];
  return {
    months,
    latest: months.findLast((m) => !m.open) ?? null,
    twelve:
      start <= shiftMonth(current, -24)
        ? { now: fromCents(now), before: fromCents(before), change: changeOf(now, before) }
        : null,
  };
}

/** `total`: o que caiu na conta. `unit`: por cota, em cotas de hoje. */
export type PaymentMeasure = "total" | "unit";
export type PaidOnce = { day: string; ticker: string; amount: string };
export type LastPayments = {
  ticker: string | null;
  count: number;
  last: PaidOnce;
  average: string;
  min: PaidOnce;
  max: PaidOnce;
  /** O último contra a média, em %. */
  lastVsAverage: string | null;
  /** Do mais antigo para o mais novo, para desenhar a evolução. */
  paid: PaidOnce[];
};

const UNIT_PLACES = 8;
/** Valor por cota (até 8 casas) em inteiro exato. */
export function toUnits(value: string): bigint {
  const [whole, fraction = ""] = value.split(".");
  return BigInt(whole + fraction.slice(0, UNIT_PLACES).padEnd(UNIT_PLACES, "0"));
}
export function fromUnits(value: bigint): string {
  const digits = value.toString().padStart(UNIT_PLACES + 1, "0");
  return `${digits.slice(0, -UNIT_PLACES)}.${digits.slice(-UNIT_PLACES)}`;
}
const SCALE = {
  total: { parse: toCents, text: fromCents },
  unit: { parse: toUnits, text: fromUnits },
};

function summarize(
  ticker: string | null,
  newest: readonly PaidOnce[],
  measure: PaymentMeasure,
): LastPayments {
  const { parse, text } = SCALE[measure];
  const total = newest.reduce((sum, p) => sum + parse(p.amount), ZERO);
  const average =
    measure === "total"
      ? divideMoney(fromCents(total), newest.length)
      : text(total / BigInt(newest.length));
  const pick = (better: (a: bigint, b: bigint) => boolean) =>
    newest.reduce((best, p) => (better(parse(p.amount), parse(best.amount)) ? p : best));
  return {
    ticker,
    count: newest.length,
    last: newest[0],
    average,
    min: pick((a, b) => a < b),
    max: pick((a, b) => a > b),
    lastVsAverage: changeOf(parse(newest[0].amount), parse(average)),
    paid: [...newest].reverse(),
  };
}

/**
 * Os últimos `count` pagamentos que já caíram: juntos e por ativo. O que o mesmo ativo pagou
 * no mesmo dia (dividendo e JCP, ou duas corretoras) é um pagamento só. Por cota, fica de fora
 * (`unknown`) o pagamento em que as cotas da época não são conhecidas.
 */
export function lastPayments(
  payments: readonly HistoryPayment[],
  count: number,
  today: string,
  measure: PaymentMeasure = "total",
): { all: LastPayments | null; tickers: LastPayments[]; unknown: number } {
  const { parse, text } = SCALE[measure];
  const once = new Map<string, PaidOnce>();
  let unknown = 0;
  for (const payment of payments) {
    const { day, ticker } = payment;
    if (day > today) continue;
    const amount = measure === "total" ? payment.amount : (payment.perUnit ?? null);
    if (amount === null) {
      unknown += 1;
      continue;
    }
    const key = `${day}|${ticker}`;
    const same = once.get(key);
    once.set(key, {
      day,
      ticker,
      amount: same ? text(parse(same.amount) + parse(amount)) : amount,
    });
  }
  const newest = [...once.values()].sort(
    (a, b) => b.day.localeCompare(a.day) || a.ticker.localeCompare(b.ticker),
  );
  if (newest.length === 0) return { all: null, tickers: [], unknown };
  const byTicker = Map.groupBy(newest, (p) => p.ticker);
  return {
    all: summarize(null, newest.slice(0, count), measure),
    tickers: [...byTicker].map(([ticker, paid]) =>
      summarize(ticker, paid.slice(0, count), measure),
    ),
    unknown,
  };
}

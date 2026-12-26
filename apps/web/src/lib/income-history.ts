/**
 * "Histórico mês a mês" dos proventos: uma linha por ano, ativo, classe ou tipo, com total,
 * média por mês e os destaques. Tudo na moeda da tela e em centavos.
 */
import type { IncomeAnnounced, IncomeKind, IncomeOutlookMonth } from "./api";
import { divideMoney, fromCents, percentOf, toCents } from "./decimal";

export type HistoryScope = "received" | "forecast" | "all";
export type HistoryBy = "year" | "ticker" | "class" | "kind";

export type HistoryPayment = {
  day: string;
  /** Já junto do principal: KNRI13 conta em KNRI11. */
  ticker: string;
  kind: IncomeKind;
  classKey: string;
  amount: string;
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
  /** Parte projetada pelo costume, sem ativo definido. */
  expected: string;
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

type Sum = { received: bigint; upcoming: bigint; expected: bigint; payments: HistoryPayment[] };
const empty = (): Sum => ({ received: ZERO, upcoming: ZERO, expected: ZERO, payments: [] });

export function incomeHistory(
  payments: readonly HistoryPayment[],
  outlook: readonly IncomeOutlookMonth[],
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
  // A projeção é da carteira inteira: não dá para dizer de qual ativo ela é.
  const filtered = filters.ticker ?? filters.classKey ?? filters.kind;
  if (by === "year" && scope !== "received" && filtered === null) {
    for (const month of outlook) {
      // `expected` já inclui o lançado, o estimado e o anunciado, que entram pelos pagamentos.
      const expected =
        toCents(month.expected) -
        toCents(month.recorded) -
        toCents(month.estimated) -
        toCents(month.announced);
      if (expected > ZERO) {
        sumOf(month.month.slice(0, 4), month.month.slice(5, 7)).expected += expected;
      }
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
        if (!cell || amountOf(cell) === ZERO) return null;
        return {
          amount: fromCents(amountOf(cell)),
          forecast: fromCents(cell.upcoming + cell.expected),
          expected: fromCents(cell.expected),
          payments: cell.payments,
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
      sum.payments.push(...cell.payments);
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
};

function summarize(ticker: string | null, newest: readonly PaidOnce[]): LastPayments {
  const total = newest.reduce((sum, p) => sum + toCents(p.amount), ZERO);
  const average = divideMoney(fromCents(total), newest.length);
  const pick = (better: (a: bigint, b: bigint) => boolean) =>
    newest.reduce((best, p) => (better(toCents(p.amount), toCents(best.amount)) ? p : best));
  return {
    ticker,
    count: newest.length,
    last: newest[0],
    average,
    min: pick((a, b) => a < b),
    max: pick((a, b) => a > b),
    lastVsAverage: changeOf(toCents(newest[0].amount), toCents(average)),
  };
}

/**
 * Os últimos `count` pagamentos que já caíram: juntos e por ativo. O que o mesmo ativo pagou
 * no mesmo dia (dividendo e JCP, ou duas corretoras) é um pagamento só.
 */
export function lastPayments(
  payments: readonly HistoryPayment[],
  count: number,
  today: string,
): { all: LastPayments | null; tickers: LastPayments[] } {
  const once = new Map<string, PaidOnce>();
  for (const { day, ticker, amount } of payments) {
    if (day > today) continue;
    const key = `${day}|${ticker}`;
    const same = once.get(key);
    once.set(key, {
      day,
      ticker,
      amount: same ? fromCents(toCents(same.amount) + toCents(amount)) : amount,
    });
  }
  const newest = [...once.values()].sort(
    (a, b) => b.day.localeCompare(a.day) || a.ticker.localeCompare(b.ticker),
  );
  if (newest.length === 0) return { all: null, tickers: [] };
  const byTicker = Map.groupBy(newest, (p) => p.ticker);
  return {
    all: summarize(null, newest.slice(0, count)),
    tickers: [...byTicker].map(([ticker, paid]) => summarize(ticker, paid.slice(0, count))),
  };
}

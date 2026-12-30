/**
 * "Tudo" (ADR 0036): junta o que está em reais com o que está em dólar, convertido pela PTAX
 * de venda mais recente. A mesma cotação vale para todas as datas, então o último ponto de um
 * gráfico bate com o total da tela e a alta do dólar não aparece como ganho de um ativo (quem
 * conta o câmbio de cada dia é a Rentabilidade, ADR 0019).
 *
 * Cada função recebe a resposta da API e devolve o mesmo formato, todo em BRL. Dinheiro em
 * centavos (`decimal.ts`), nunca em `number`.
 */
import type {
  ClassSlice,
  Contributions,
  CurrencySummary,
  Holding,
  IncomeAnalysis,
  IncomeCheckedMonth,
  IncomeEventItem,
  IncomeGroup,
  IncomeOutlookAsset,
  IncomeOutlookMonth,
  IncomeOverview,
  IncomeSummary,
  MonthFlow,
  MonthlyGains,
  Portfolio,
  Position,
  Sale,
  SharedFinance,
  SharedView,
  Snapshot,
  ValueHistory,
  ValuePoint,
  YearCosts,
} from "./api";
import { type ClassKey, classKey } from "./class-key";
import { convertMoney, convertPrice, divideMoney, percentOf, sumMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";
import { positionValue } from "./weights";

type Currencied = { currency: CurrencyCode };
/** Os campos de texto (dinheiro ou nulo) de `T`. */
type MoneyKey<T> = {
  [K in keyof T]-?: Exclude<T[K], undefined> extends string | null ? K : never;
}[keyof T];

/** O item em reais: os campos de dinheiro dados, convertidos quando ele está em dólar. */
function moneyInReais<T extends Currencied>(item: T, rate: string, keys: MoneyKey<T>[]): T {
  if (item.currency === "BRL") return item;
  const next: T = { ...item, currency: "BRL" };
  for (const key of keys) {
    const value = item[key] as string | null;
    if (value !== null) next[key] = convertMoney(value, rate) as T[typeof key];
  }
  return next;
}

/** Junta os itens de mesma chave, na ordem em que a chave aparece. */
function merge<T, K>(items: readonly T[], keyOf: (item: T) => K, join: (same: T[]) => T): T[] {
  const groups = new Map<K, T[]>();
  for (const item of items) {
    const key = keyOf(item);
    const same = groups.get(key);
    if (same) same.push(item);
    else groups.set(key, [item]);
  }
  return [...groups.values()].map((same) => (same.length === 1 ? same[0] : join(same)));
}

const sumOf = <T>(items: readonly T[], pick: (item: T) => string) => sumMoney(items.map(pick));

/** Soma do que há; `null` só quando não há nenhum. */
function sumKnown(values: (string | null)[]): string | null {
  const known = values.filter((value) => value !== null);
  return known.length === 0 ? null : sumMoney(known);
}

const byMonth = (a: { month: string }, b: { month: string }) => a.month.localeCompare(b.month);
const byMoney = (a: string, b: string) => {
  const diff = toCents(b) - toCents(a);
  return diff > BigInt(0) ? 1 : diff < BigInt(0) ? -1 : 0;
};

// --- Carteira ---------------------------------------------------------------------------

function positionInReais(position: Position, rate: string): Position {
  if (position.currency === "BRL") return position;
  const price = (value: string | null) => (value === null ? null : convertPrice(value, rate));
  return {
    ...moneyInReais(position, rate, [
      "total_cost",
      "market_value",
      "unrealized_profit",
      "income_received",
      "total_return",
      "day_change",
      "target_gap",
    ]),
    average_cost: convertPrice(position.average_cost, rate),
    market_price: price(position.market_price),
    ceiling_price: price(position.ceiling_price),
    bazin_ceiling: price(position.bazin_ceiling),
    recurring_per_share: price(position.recurring_per_share),
  };
}

export const holdingInReais = (holding: Holding, rate: string): Holding =>
  moneyInReais(holding, rate, ["current_value", "deposits", "withdrawals", "yield_amount"]);

/** Os resumos das moedas num só, em reais. */
export function summaryInReais(
  summaries: readonly CurrencySummary[],
  /** Já em reais: a % do resultado é sobre o custo de quem tem cotação. */
  positions: readonly Position[],
  rate: string,
): CurrencySummary | null {
  if (summaries.length === 0) return null;
  const all = summaries.map((item) =>
    moneyInReais(item, rate, [
      "total_cost",
      "realized_profit",
      "market_value",
      "unrealized_profit",
      "current_value",
      "holdings_value",
      "net_worth",
      "income_received",
      "total_return",
    ]),
  );
  const totalReturn = sumKnown(all.map((s) => s.total_return));
  const priced = positions.filter((p) => p.total_return !== null);
  return {
    currency: "BRL",
    total_cost: sumOf(all, (s) => s.total_cost),
    realized_profit: sumOf(all, (s) => s.realized_profit),
    market_value: sumKnown(all.map((s) => s.market_value)),
    unrealized_profit: sumKnown(all.map((s) => s.unrealized_profit)),
    positions_without_quote: all.reduce((total, s) => total + s.positions_without_quote, 0),
    current_value: sumOf(all, (s) => s.current_value),
    holdings_value: sumOf(all, (s) => s.holdings_value),
    net_worth: sumOf(all, (s) => s.net_worth),
    income_received: sumOf(all, (s) => s.income_received),
    total_return: totalReturn,
    total_return_pct:
      totalReturn === null
        ? null
        : percentOf(
            totalReturn,
            sumOf(priced, (p) => p.total_cost),
            2,
          ),
  };
}

/**
 * A carteira inteira em reais. Os pesos passam a ser sobre tudo; as metas somem das classes,
 * porque cada moeda tem as suas (100% dos reais, 100% dos dólares) e não se somam.
 */
export function portfolioInReais(data: Portfolio, rate: string): Portfolio {
  const converted = data.positions.map((p) => positionInReais(p, rate));
  const summary = summaryInReais(data.summary, converted, rate);
  const whole = summary?.net_worth ?? "0.00";
  const weight = (value: string) => percentOf(value, whole, 2) ?? "0.00";
  const slices = data.classes.map((c) =>
    moneyInReais<ClassSlice>(c, rate, ["current_value", "total_cost"]),
  );
  return {
    ...data,
    summary: summary ? [summary] : [],
    positions: converted.map((p) => ({ ...p, weight_pct: weight(positionValue(p)) })),
    realized: data.realized.map((sale) => saleInReais(sale, rate)),
    classes: merge<ClassSlice, ClassKey>(slices, classKey, (same) => ({
      ...same[0],
      current_value: sumOf(same, (c) => c.current_value),
      total_cost: sumOf(same, (c) => c.total_cost),
      positions: same.reduce((total, c) => total + c.positions, 0),
    })).map((c) => ({
      ...c,
      weight_pct: weight(c.current_value),
      target_pct: null,
      target_gap: null,
    })),
    holdings: data.holdings.map((h) => holdingInReais(h, rate)),
    trading_costs: costsInReais(data.trading_costs, rate),
  };
}

export const saleInReais = (sale: Sale, rate: string): Sale =>
  moneyInReais(sale, rate, ["proceeds", "cost_basis", "profit"]);

export function costsInReais(costs: readonly YearCosts[], rate: string): YearCosts[] {
  return merge(
    costs.map((item) => moneyInReais(item, rate, ["amount"])),
    (item) => item.year,
    (same) => ({ ...same[0], amount: sumOf(same, (c) => c.amount) }),
  ).sort((a, b) => b.year - a.year);
}

/** Compras e vendas de cada mês, somando as moedas. */
export function flowsInReais(flows: readonly MonthFlow[], rate: string): MonthFlow[] {
  return merge(
    flows.map((f) => moneyInReais(f, rate, ["bought", "sold", "invested"])),
    (f) => f.month,
    (same) => ({
      ...same[0],
      bought: sumOf(same, (f) => f.bought),
      sold: sumOf(same, (f) => f.sold),
      invested: sumOf(same, (f) => f.invested),
    }),
  ).sort(byMonth);
}

// --- Séries e comparações ---------------------------------------------------------------

/**
 * A evolução das duas moedas numa só. Os pregões do Brasil e dos EUA não caem nos mesmos dias:
 * no dia em que só um abriu, o outro repete o último valor.
 */
export function valueHistoryInReais(
  brl: ValueHistory,
  usd: ValueHistory,
  rate: string,
): ValueHistory {
  const convert = (p: ValuePoint): ValuePoint => ({
    ...p,
    invested: convertMoney(p.invested, rate),
    market_value: convertMoney(p.market_value, rate),
    income: convertMoney(p.income, rate),
    gain: convertMoney(p.gain, rate),
    contributed: convertMoney(p.contributed, rate),
  });
  const sides = [brl.points, usd.points.map(convert)];
  const dates = [...new Set(sides.flat().map((p) => p.date))].sort();
  const next = [0, 0];
  const last: (ValuePoint | null)[] = [null, null];
  const points = dates.map((date): ValuePoint => {
    sides.forEach((side, i) => {
      while (next[i] < side.length && side[next[i]].date <= date) last[i] = side[next[i]++];
    });
    const now = last.filter((p) => p !== null);
    const invested = sumOf(now, (p) => p.invested);
    const gain = sumOf(now, (p) => p.gain);
    return {
      date,
      invested,
      market_value: sumOf(now, (p) => p.market_value),
      income: sumOf(now, (p) => p.income),
      without_price: now.reduce((total, p) => total + p.without_price, 0),
      gain,
      gain_pct: percentOf(gain, invested, 2),
      contributed: sumOf(now, (p) => p.contributed),
    };
  });
  return { ...brl, points };
}

export function contributionsInReais(
  brl: Contributions,
  usd: Contributions,
  rate: string,
): Contributions {
  const convert = (value: string) => convertMoney(value, rate);
  return {
    ...brl,
    assets: [
      ...brl.assets,
      ...usd.assets.map((a) => ({
        ...a,
        start: convert(a.start),
        end: convert(a.end),
        money_in: convert(a.money_in),
        income: convert(a.income),
        gain: convert(a.gain),
      })),
    ],
  };
}

export function monthlyGainsInReais(
  brl: MonthlyGains,
  usd: MonthlyGains,
  rate: string,
): MonthlyGains {
  const byMonthOf = (side: MonthlyGains) => new Map(side.months.map((m) => [m.month, m.assets]));
  const [reais, dollars] = [byMonthOf(brl), byMonthOf(usd)];
  const convert = (value: string) => convertMoney(value, rate);
  return {
    ...brl,
    months: [...new Set([...reais.keys(), ...dollars.keys()])].sort().map((month) => ({
      month,
      assets: [
        ...(reais.get(month) ?? []),
        ...(dollars.get(month) ?? []).map((a) => ({
          ...a,
          start: convert(a.start),
          end: convert(a.end),
          money_in: convert(a.money_in),
          income: convert(a.income),
          gain: convert(a.gain),
        })),
      ],
    })),
  };
}

export function snapshotInReais(brl: Snapshot, usd: Snapshot, rate: string): Snapshot {
  const convert = <T extends { value: string }>(side: T): T => ({
    ...side,
    value: convertMoney(side.value, rate),
  });
  return {
    ...brl,
    assets: [
      ...brl.assets,
      ...usd.assets.map((a) => ({ ...a, then: convert(a.then), now: convert(a.now) })),
    ],
  };
}

// --- Proventos --------------------------------------------------------------------------

export function incomeEventInReais(event: IncomeEventItem, rate: string): IncomeEventItem {
  if (event.currency === "BRL") return event;
  return {
    ...moneyInReais(event, rate, ["amount", "gross_amount"]),
    per_share: event.per_share === null ? null : convertPrice(event.per_share, rate),
    per_unit: event.per_unit === null ? null : convertPrice(event.per_unit, rate, PER_SHARE_PLACES),
  };
}

function incomeSummaryInReais(summaries: IncomeSummary[], rate: string): IncomeSummary[] {
  if (summaries.length === 0) return [];
  const all = summaries.map((s) =>
    moneyInReais(s, rate, [
      "total",
      "last_12_months",
      "monthly_average",
      "this_month",
      "previous_month",
      "upcoming",
      "estimated_total",
      "estimated_12_months",
      "estimated_this_month",
    ]),
  );
  const months = Math.max(...all.map((s) => s.average_months));
  const year = sumOf(all, (s) => s.last_12_months);
  return [
    {
      currency: "BRL",
      total: sumOf(all, (s) => s.total),
      last_12_months: year,
      // Desde o primeiro provento de qualquer moeda: não é a soma das duas médias.
      monthly_average: months === 0 ? "0.00" : divideMoney(year, months),
      average_months: months,
      this_month: sumOf(all, (s) => s.this_month),
      previous_month: sumOf(all, (s) => s.previous_month),
      upcoming: sumOf(all, (s) => s.upcoming),
      estimated_total: sumOf(all, (s) => s.estimated_total),
      estimated_12_months: sumOf(all, (s) => s.estimated_12_months),
      estimated_this_month: sumOf(all, (s) => s.estimated_this_month),
    },
  ];
}

const PER_SHARE_PLACES = 8;
const ASSET_MONEY = [
  "recorded",
  "estimated",
  "announced",
  "expected",
  "low",
  "eventual",
  "projected",
  "projected_low",
] as const;

function outlookAssetInReais(asset: IncomeOutlookAsset, rate: string): IncomeOutlookAsset {
  if (asset.currency === "BRL") return asset;
  const price = (value: string) => convertPrice(value, rate, PER_SHARE_PLACES);
  const paid = asset.per_share;
  return {
    ...moneyInReais(asset, rate, [...ASSET_MONEY]),
    per_share: paid && {
      ...paid,
      normal: price(paid.normal),
      low: price(paid.low),
      eventual: price(paid.eventual),
    },
  };
}

/** Os meses das duas moedas juntos. O total é a soma dos ativos já convertidos. */
function outlookInReais(months: IncomeOutlookMonth[], rate: string): IncomeOutlookMonth[] {
  return merge(
    months.map((m) => ({ ...m, assets: m.assets.map((a) => outlookAssetInReais(a, rate)) })),
    (m) => m.month,
    (same) => {
      const assets = same
        .flatMap((m) => m.assets)
        .sort((a, b) => byMoney(a.expected, b.expected) || byMoney(a.eventual, b.eventual));
      return {
        month: same[0].month,
        currency: "BRL" as const,
        recorded: sumOf(assets, (a) => a.recorded),
        estimated: sumOf(assets, (a) => a.estimated),
        announced: sumOf(assets, (a) => a.announced),
        expected: sumOf(assets, (a) => a.expected),
        low: sumOf(assets, (a) => a.low),
        eventual: sumOf(assets, (a) => a.eventual),
        assets,
      };
    },
  ).sort(byMonth);
}

const pick = <T, K extends keyof T>(item: T, keys: readonly K[]) =>
  Object.fromEntries(keys.map((key) => [key, item[key]])) as Pick<T, K>;

function checkedInReais(months: IncomeCheckedMonth[], rate: string): IncomeCheckedMonth[] {
  const keys = ["projected", "low", "received"] as const;
  return merge(
    months.map((m) => ({
      ...m,
      assets: m.assets.map((a) => {
        const inReais = moneyInReais({ ...a, currency: m.currency }, rate, [...keys]);
        return { ticker: a.ticker, ...pick(inReais, keys) };
      }),
    })),
    (m) => m.month,
    (same) => {
      const assets = same.flatMap((m) => m.assets);
      return {
        month: same[0].month,
        currency: "BRL" as const,
        projected: sumOf(assets, (a) => a.projected),
        low: sumOf(assets, (a) => a.low),
        received: sumOf(assets, (a) => a.received),
        assets,
      };
    },
  ).sort(byMonth);
}

export function incomeInReais(data: IncomeOverview, rate: string): IncomeOverview {
  const addMonth = <T extends { amount: string }>(same: T[]): T => ({
    ...same[0],
    amount: sumOf(same, (m) => m.amount),
  });
  return {
    ...data,
    summary: incomeSummaryInReais(data.summary, rate),
    months: merge(
      data.months.map((m) => moneyInReais(m, rate, ["amount"])),
      (m) => m.month,
      addMonth,
    ).sort(byMonth),
    tickers: data.tickers
      .map((t) => ({
        ...moneyInReais(t, rate, ["last_12_months", "total", "current_12_months"]),
        parts: partsInReais(t, rate),
      }))
      .sort((a, b) => byMoney(a.last_12_months, b.last_12_months) || byMoney(a.total, b.total)),
    outlook: outlookInReais(data.outlook, rate),
    this_month: outlookInReais(data.this_month, rate),
    checked: checkedInReais(data.checked, rate),
    events: data.events.map((e) => incomeEventInReais(e, rate)),
  };
}

function partsInReais<P extends { total: string }>(
  item: Currencied & { parts?: P[] },
  rate: string,
): P[] | undefined {
  if (item.currency === "BRL") return item.parts;
  return item.parts?.map((part) => ({ ...part, total: convertMoney(part.total, rate) }));
}

/** Os grupos das duas moedas, com a parte de cada um refeita sobre o total em reais. */
function groupsInReais(groups: IncomeGroup[], total: string, rate: string): IncomeGroup[] {
  return merge(
    groups.map((g) => ({
      ...moneyInReais(g, rate, ["total", "monthly_average"]),
      parts: partsInReais(g, rate),
    })),
    (g) => g.key,
    (same) => ({
      ...same[0],
      total: sumOf(same, (g) => g.total),
      monthly_average: sumOf(same, (g) => g.monthly_average),
      // Um mês em que as duas moedas pagaram contaria duas vezes: não dá para somar.
      months_paid: null,
    }),
  )
    .map((g) => ({ ...g, share_pct: percentOf(g.total, total, 2) ?? "0.00" }))
    .sort((a, b) => byMoney(a.total, b.total) || a.key.localeCompare(b.key));
}

export function incomeAnalysisInReais(data: IncomeAnalysis, rate: string): IncomeAnalysis {
  const totals = data.totals.map((t) => moneyInReais(t, rate, ["total", "monthly_average"]));
  const total = sumOf(totals, (t) => t.total);
  const groups = (list: IncomeGroup[]) => groupsInReais(list, total, rate);
  return {
    ...data,
    totals:
      totals.length === 0
        ? []
        : [
            {
              currency: "BRL",
              total,
              monthly_average: sumOf(totals, (t) => t.monthly_average),
            },
          ],
    by_month: merge(
      data.by_month.map((m) => moneyInReais(m, rate, ["amount"])),
      (m) => m.month,
      (same) => ({ ...same[0], amount: sumOf(same, (m) => m.amount) }),
    ).sort(byMonth),
    by_kind: groups(data.by_kind),
    by_class: groups(data.by_class),
    by_sector: groups(data.by_sector),
    by_ticker: groups(data.by_ticker),
    by_origin: groups(data.by_origin),
    by_code: groups(data.by_code),
    rolling_average: merge(
      data.rolling_average.map((r) => moneyInReais(r, rate, ["amount"])),
      (r) => r.month,
      (same) => {
        // Cada média tem a sua janela: volta à soma antes de dividir pela maior.
        const months = Math.max(...same.map((r) => r.months));
        const sum = sumMoney(same.flatMap((r) => Array<string>(r.months).fill(r.amount)));
        return { ...same[0], months, amount: divideMoney(sum, months) };
      },
    ).sort(byMonth),
    month_split: merge(
      data.month_split.map((m) => moneyInReais(m, rate, ["amount"])),
      (m) => `${m.month} ${m.key}`,
      (same) => ({ ...same[0], amount: sumOf(same, (m) => m.amount) }),
    ).sort(byMonth),
  };
}

/** Finanças compartilhadas (ADR 0022) com as duas moedas somadas em reais. */
export function sharedFinanceInReais(data: SharedFinance, rate: string): SharedFinance {
  return {
    ...data,
    balances: merge(
      data.balances.map((b) => moneyInReais(b, rate, ["cash", "cards"])),
      (b) => b.currency,
      (same) => ({
        ...same[0],
        cash: sumOf(same, (b) => b.cash),
        cards: sumOf(same, (b) => b.cards),
      }),
    ),
    flows: merge(
      data.flows.map((f) => moneyInReais(f, rate, ["income", "expense"])),
      (f) => f.month,
      (same) => ({
        ...same[0],
        income: sumOf(same, (f) => f.income),
        expense: sumOf(same, (f) => f.expense),
      }),
    ),
    categories: merge(
      data.categories.map((c) => moneyInReais(c, rate, ["total"])),
      (c) => `${c.kind} ${c.name ?? ""}`,
      (same) => ({ ...same[0], total: sumOf(same, (c) => c.total) }),
    ),
  };
}

/** A carteira e os proventos compartilhados (só os campos que essa visão recebe) em reais. */
export function sharedViewInReais(
  { portfolio, income }: Pick<SharedView, "portfolio" | "income">,
  rate: string,
): Pick<SharedView, "portfolio" | "income"> {
  const summary = portfolio.summary.map((s) =>
    moneyInReais(s, rate, [
      "total_cost",
      "market_value",
      "unrealized_profit",
      "current_value",
      "holdings_value",
      "net_worth",
      "income_received",
    ]),
  );
  const whole = sumOf(summary, (s) => s.net_worth);
  const received = income.summary.map((s) =>
    moneyInReais(s, rate, ["total", "last_12_months", "monthly_average", "estimated_12_months"]),
  );
  const months = Math.max(0, ...received.map((s) => s.average_months));
  return {
    portfolio: {
      ...portfolio,
      summary: merge(
        summary,
        (s) => s.currency,
        (same) => ({
          currency: "BRL",
          total_cost: sumOf(same, (s) => s.total_cost),
          market_value: sumKnown(same.map((s) => s.market_value)),
          unrealized_profit: sumKnown(same.map((s) => s.unrealized_profit)),
          current_value: sumOf(same, (s) => s.current_value),
          holdings_value: sumOf(same, (s) => s.holdings_value),
          net_worth: whole,
          income_received: sumOf(same, (s) => s.income_received),
        }),
      ),
      positions: portfolio.positions
        .map((p) =>
          p.currency === "BRL"
            ? p
            : {
                ...moneyInReais(p, rate, ["total_cost", "market_value", "income_received"]),
                average_cost: convertPrice(p.average_cost, rate),
                market_price: p.market_price && convertPrice(p.market_price, rate),
              },
        )
        .map((p) => ({
          ...p,
          weight_pct: percentOf(p.market_value ?? p.total_cost, whole, 2) ?? "0.00",
        })),
      holdings: portfolio.holdings.map((h) => moneyInReais(h, rate, ["current_value"])),
    },
    income: {
      ...income,
      summary: merge(
        received,
        (s) => s.currency,
        (same) => {
          const year = sumOf(same, (s) => s.last_12_months);
          return {
            currency: "BRL",
            total: sumOf(same, (s) => s.total),
            last_12_months: year,
            monthly_average: months === 0 ? "0.00" : divideMoney(year, months),
            average_months: months,
            estimated_12_months: sumOf(same, (s) => s.estimated_12_months),
          };
        },
      ),
      months: merge(
        income.months.map((m) => moneyInReais(m, rate, ["amount"])),
        (m) => m.month,
        (same) => ({ ...same[0], amount: sumOf(same, (m) => m.amount) }),
      ).sort(byMonth),
      events: income.events.map((e) => moneyInReais(e, rate, ["amount"])),
    },
  };
}

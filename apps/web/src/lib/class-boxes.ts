/**
 * Posições por classe: uma caixa por classe (ações, FIIs, renda fixa…) com os totais, as
 * colunas que se ordenam e a ordem das caixas. Tudo compara e soma as strings decimais da
 * API sem `number`. A ordem das caixas é preferência de interface: fica só neste navegador,
 * por pessoa e moeda (a chave leva um resumo do e-mail, nunca o e-mail).
 */
import { compareDecimal, passesAssetLimit } from "./analysis";
import type { AssetPriceTrend, ClassSlice, CustomClass, Holding, Position } from "./api";
import { type ClassKey, classColor, classKey, classNameOf, classOptions } from "./class-key";
import type { Limits } from "./concentration";
import { percentOf, subtractMoney, sumMoney } from "./decimal";
import { type CurrencyCode, isNegative } from "./format";
import { matchesSearch } from "./positions";
import { ownerTag } from "./start-screen";
import { positionValue } from "./weights";

export type BoxRow = { position: Position; trend: AssetPriceTrend | null; buy: BuyHint };

export type ClassBox = {
  /** A classe fixa ou o id da criada pela pessoa. */
  assetClass: ClassKey;
  name: string;
  color: string;
  rows: BoxRow[];
  /** Investimentos acompanhados pelo valor (renda fixa, fundos, conta), sem a reserva. */
  holdings: Holding[];
  /** Quanto a caixa vale hoje e quanto foi aplicado. */
  value: string;
  cost: string;
  /** % da caixa na carteira inteira da moeda; `null` sem total. */
  weight: string | null;
  /** Meta da classe e quanto falta (+) ou sobra (−); `null` sem meta. */
  target: string | null;
  gap: string | null;
  totals: BoxTotals;
};

/** Os totais do cabeçalho da caixa; `null` = sem o dado (nunca um zero inventado). */
export type BoxTotals = {
  /** (valor de hoje − aplicado) ÷ aplicado, só dos ativos com cotação. */
  change: string | null;
  /** O mesmo com os proventos, somado ao rendimento da renda fixa sobre o aportado. */
  returned: string | null;
  /** Quanto os ativos mudaram hoje. */
  day: string | null;
  income: string;
  /** Ativos que ficaram fora das porcentagens: sem cotação ou de rendimento desconhecido. */
  left_out: number;
};

export function boxTotals(positions: readonly Position[], holdings: readonly Holding[]): BoxTotals {
  const priced = positions.filter((p) => p.unrealized_profit !== null && p.total_return !== null);
  const known = holdings.filter((h) => !h.incomplete);
  const moved = priced.filter((p) => p.day_change !== null);
  const cost = sumMoney(priced.map((p) => p.total_cost));
  const day = sumMoney(moved.map((p) => p.day_change ?? "0"));
  const before = subtractMoney(sumMoney(moved.map(positionValue)), day);
  return {
    change: percentOf(sumMoney(priced.map((p) => p.unrealized_profit ?? "0")), cost, 2),
    returned: percentOf(
      sumMoney([...priced.map((p) => p.total_return ?? "0"), ...known.map((h) => h.yield_amount)]),
      sumMoney([cost, ...known.map((h) => h.deposits)]),
      2,
    ),
    day: moved.length === 0 ? null : percentOf(day, before, 2),
    income: sumMoney(positions.map((p) => p.income_received)),
    left_out: positions.length - priced.length + (holdings.length - known.length),
  };
}

// --- Comprar ou não ---------------------------------------------------------------------

export type BuyHint = { kind: "yes" | "no" | "none"; reason: string };

/**
 * Comprar ou não, pelos critérios da própria pessoa: a mesma regra de "Comprar para
 * rebalancear" (`buyRecommendations`), aqui com o motivo. Não é recomendação de compra.
 */
export function buyHint(p: Position, classes: readonly ClassSlice[], limits: Limits): BuyHint {
  if (p.target_gap === null) return { kind: "none", reason: "sem peso-alvo" };
  const slice = classes.find((c) => c.currency === p.currency && classKey(c) === classKey(p));
  if (
    slice &&
    slice.target_pct !== null &&
    slice.target_gap !== null &&
    compareDecimal(slice.target_gap, "0") <= 0
  ) {
    return { kind: "no", reason: "a classe já está no peso-alvo" };
  }
  if (compareDecimal(p.target_gap, "0") <= 0) return { kind: "no", reason: "já está no peso-alvo" };
  if (p.ceiling_gap_pct !== null && isNegative(p.ceiling_gap_pct)) {
    return { kind: "no", reason: "acima do preço teto" };
  }
  if (passesAssetLimit(p.weight_pct, limits)) {
    return { kind: "no", reason: "passou do seu limite por ativo" };
  }
  return { kind: "yes", reason: "abaixo do peso-alvo" };
}

// --- Colunas e ordem --------------------------------------------------------------------

export type ColumnKey =
  | "ticker"
  | "quantity"
  | "average"
  | "price"
  | "day"
  | "trend"
  | "result"
  | "total_return"
  | "value"
  | "cost"
  | "income"
  | "class_weight"
  | "weight"
  | "target"
  | "buy"
  | "broker";

export type BoxSort = { key: ColumnKey; descending: boolean };
export const DEFAULT_SORT: BoxSort = { key: "ticker", descending: false };

export const COLUMN_LABEL: Record<ColumnKey, string> = {
  ticker: "Ativo",
  quantity: "Quantidade",
  average: "Preço médio",
  price: "Preço atual",
  day: "Hoje",
  trend: "Tendência",
  result: "Variação",
  total_return: "Rentabilidade",
  value: "Valor atual",
  cost: "Valor aplicado (custo)",
  income: "Proventos",
  class_weight: "% na classe",
  weight: "% na carteira",
  target: "Peso-alvo",
  buy: "Comprar?",
  broker: "Corretora",
};

/** O peso é sobre a parte daquela moeda: em "Tudo", 100% não é a carteira inteira. */
export const weightLabel = (currency: CurrencyCode) =>
  currency === "BRL" ? "% dos reais" : "% dos dólares";

export const columnLabel = (key: ColumnKey, currency: CurrencyCode) =>
  key === "weight" ? weightLabel(currency) : COLUMN_LABEL[key];

/** O que cada coluna quer dizer, para a dica do cabeçalho. */
export const COLUMN_HINT: Partial<Record<ColumnKey, string>> = {
  result: "Quanto o preço atual está acima ou abaixo do seu preço médio",
  total_return: "A variação somada aos proventos recebidos, sobre o que você investiu",
  class_weight: "Parte do ativo no valor dos ativos da classe",
  weight: "Parte do ativo no que você tem nesta moeda, com a renda fixa e sem a reserva",
  target: "O peso-alvo do ativo dentro da classe",
  buy: "Pelo seu peso-alvo, preço teto e limite por ativo",
  broker: "Onde você comprou e ainda tem saldo, pelos lançamentos",
};

/** Colunas que só fazem sentido com as cotações ligadas. */
export const QUOTE_COLUMNS: ReadonlySet<ColumnKey> = new Set([
  "price",
  "day",
  "trend",
  "result",
  "total_return",
]);

const BUY_RANK: Record<BuyHint["kind"], string> = { yes: "2", no: "1", none: "0" };
const TEXT_COLUMNS: ReadonlySet<ColumnKey> = new Set(["ticker", "broker"]);

export const trendChange = (trend: AssetPriceTrend | null, days: number): string | null =>
  trend?.changes.find((change) => change.days === days)?.change_pct ?? null;

function pickValue(row: BoxRow, key: ColumnKey, days: number): string | null {
  const p = row.position;
  switch (key) {
    case "ticker":
      return p.ticker;
    case "quantity":
      return p.quantity;
    case "average":
      return p.average_cost;
    case "price":
      return p.market_price;
    case "day":
      return p.day_change_pct;
    case "trend":
      return trendChange(row.trend, days);
    case "result":
      return p.unrealized_pct;
    case "total_return":
      return p.total_return_pct;
    case "value":
      return positionValue(p);
    case "cost":
      return p.total_cost;
    case "income":
      return p.income_received;
    case "class_weight":
      return p.class_weight_pct;
    case "weight":
      return p.weight_pct;
    case "target":
      return p.target_pct;
    case "buy":
      return BUY_RANK[row.buy.kind];
    case "broker":
      return brokersText(p);
  }
}

/** "Inter, XP"; `null` sem corretora informada. */
export function brokersText(p: Position): string | null {
  return p.brokers && p.brokers.length > 0 ? p.brokers.join(", ") : null;
}

/** Ordena por uma coluna; quem não tem o dado fica no fim, nos dois sentidos. */
export function sortRows(rows: BoxRow[], sort: BoxSort, days: number): BoxRow[] {
  const text = TEXT_COLUMNS.has(sort.key);
  return [...rows].sort((a, b) => {
    const tie = a.position.ticker.localeCompare(b.position.ticker);
    const x = pickValue(a, sort.key, days);
    const y = pickValue(b, sort.key, days);
    if (x === null || y === null) return x === y ? tie : x === null ? 1 : -1;
    const order = text ? x.localeCompare(y, "pt-BR") : compareDecimal(x, y);
    return (sort.descending ? -order : order) || tie;
  });
}

/** Clique no cabeçalho: texto começa em A–Z e número no maior; clicar de novo inverte. */
export function nextSort(current: BoxSort, key: ColumnKey): BoxSort {
  if (current.key === key) return { key, descending: !current.descending };
  return { key, descending: !TEXT_COLUMNS.has(key) };
}

// --- As caixas --------------------------------------------------------------------------

export function classBoxes({
  positions,
  holdings,
  currency,
  netWorth,
  order,
  assetClass = null,
  search = "",
  classes = [],
  limits,
  trends,
  custom = [],
}: {
  /** Já filtradas pela moeda, classe e busca. */
  positions: Position[];
  holdings: Holding[];
  currency: CurrencyCode;
  netWorth: string | null;
  order: ClassKey[];
  assetClass?: ClassKey | null;
  search?: string;
  classes?: readonly ClassSlice[];
  limits: Limits;
  trends: ReadonlyMap<string, AssetPriceTrend>;
  /** Classes criadas pela pessoa. */
  custom?: readonly CustomClass[];
}): ClassBox[] {
  const known = new Map(classOptions(currency, custom).map((c) => [classKey(c), c]));
  const others = holdings.filter(
    (h) =>
      h.currency === currency &&
      !h.is_emergency_reserve &&
      !h.closed &&
      (assetClass === null || classKey(h) === assetClass) &&
      matchesSearch(search, h.name, h.institution),
  );
  return sortedClasses(currency, order, custom).flatMap((value) => {
    const of = known.get(value);
    if (!of) return [];
    const mine = positions.filter((p) => classKey(p) === value);
    const held = others
      .filter((h) => classKey(h) === value)
      .sort((a, b) => a.name.localeCompare(b.name, "pt-BR"));
    if (mine.length === 0 && held.length === 0) return [];
    const slice = classes.find((c) => c.currency === currency && classKey(c) === value);
    const total = sumMoney([...mine.map(positionValue), ...held.map((h) => h.current_value)]);
    return [
      {
        assetClass: value,
        name: classNameOf(of),
        color: classColor(of, custom),
        rows: mine.map((position) => ({
          position,
          trend: trends.get(position.ticker) ?? null,
          buy: buyHint(position, classes, limits),
        })),
        holdings: held,
        value: total,
        cost: sumMoney([...mine.map((p) => p.total_cost), ...held.map(investedIn)]),
        weight: netWorth === null ? null : percentOf(total, netWorth, 2),
        target: slice?.target_pct ?? null,
        gap: slice?.target_gap ?? null,
        totals: boxTotals(mine, held),
      },
    ];
  });
}

/** Aportes menos resgates; quem já resgatou mais do que aplicou não tem custo restante. */
export function investedIn(holding: Pick<Holding, "deposits" | "withdrawals">): string {
  const left = subtractMoney(holding.deposits, holding.withdrawals);
  return isNegative(left) ? "0.00" : left;
}

// --- Ordem das caixas -------------------------------------------------------------------

/** Todas as classes da moeda: as da ordem guardada primeiro, depois as que faltam nela. */
export function sortedClasses(
  currency: CurrencyCode,
  order: readonly ClassKey[],
  custom: readonly CustomClass[] = [],
): ClassKey[] {
  const known = classOptions(currency, custom).map(classKey);
  const first = [...new Set(order)].filter((value) => known.includes(value));
  return [...first, ...known.filter((value) => !first.includes(value))];
}

/** Põe `moved` no lugar de `target` (as que estão no meio andam uma casa). */
export function moveClass(
  order: readonly ClassKey[],
  moved: ClassKey,
  target: ClassKey,
): ClassKey[] {
  const from = order.indexOf(moved);
  const to = order.indexOf(target);
  if (from < 0 || to < 0 || from === to) return [...order];
  const next = order.filter((value) => value !== moved);
  next.splice(to, 0, moved);
  return next;
}

const orderKey = (email: string, currency: CurrencyCode) =>
  `carteira:class-order:${ownerTag(email)}:${currency}`;

export function loadClassOrder(
  email: string,
  currency: CurrencyCode,
  custom: readonly CustomClass[] = [],
): ClassKey[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(orderKey(email, currency)) ?? "[]");
    // Só as classes que existem: o que está no navegador nunca vira uma caixa desconhecida.
    return Array.isArray(saved) ? sortedClasses(currency, saved as ClassKey[], custom) : [];
  } catch {
    return [];
  }
}

export function saveClassOrder(email: string, currency: CurrencyCode, order: ClassKey[]): void {
  try {
    localStorage.setItem(orderKey(email, currency), JSON.stringify(order));
  } catch {
    // armazenamento bloqueado: a ordem só não é lembrada
  }
}

// --- Caixas recolhidas ------------------------------------------------------------------

const closedKey = (email: string, currency: CurrencyCode) =>
  `carteira:class-closed:${ownerTag(email)}:${currency}`;

/** As classes que a pessoa recolheu; o que não é uma classe da moeda é ignorado. */
export function loadClosedClasses(
  email: string,
  currency: CurrencyCode,
  custom: readonly CustomClass[] = [],
): ClassKey[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(closedKey(email, currency)) ?? "[]");
    return Array.isArray(saved)
      ? classOptions(currency, custom)
          .map(classKey)
          .filter((c) => saved.includes(c))
      : [];
  } catch {
    return [];
  }
}

export function saveClosedClasses(
  email: string,
  currency: CurrencyCode,
  closed: readonly ClassKey[],
): void {
  try {
    localStorage.setItem(closedKey(email, currency), JSON.stringify(closed));
  } catch {
    // armazenamento bloqueado: só não é lembrado
  }
}

// --- Lista resumida no celular ------------------------------------------------------------

const fullKey = (email: string) => `carteira:positions-full:${ownerTag(email)}`;

/** No celular a lista abre resumida (uma linha por ativo), a não ser que a pessoa tenha mudado. */
export function loadFullList(email: string): boolean {
  try {
    return localStorage.getItem(fullKey(email)) === "1";
  } catch {
    return false;
  }
}

export function saveFullList(email: string, full: boolean): void {
  try {
    localStorage.setItem(fullKey(email), full ? "1" : "0");
  } catch {
    // armazenamento bloqueado: só não é lembrado
  }
}

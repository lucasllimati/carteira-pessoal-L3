/**
 * Avisos da visão geral: o que pede uma ação da pessoa agora, em ordem de importância,
 * só na moeda escolhida. Saldos desatualizados da renda fixa têm o aviso próprio
 * (`StaleBalances`).
 */
import { isStaleQuote } from "./stale-quotes";
import { compareDecimal } from "./analysis";
import type {
  ClassSlice,
  Portfolio,
  Position,
  PriceAlert,
  RebalanceReminder,
  TickerTarget,
  WatchItem,
} from "./api";
import { classKey } from "./class-key";
import { concentration, NO_LIMITS, type Limits } from "./concentration";
import type { CurrencyCode } from "./format";
import { todayIso } from "./forms";
import { tickerTargetsSum } from "./rebalance";
import { offTarget, reviewDue } from "./rebalance-reminder";

export type AlertKind =
  | "class_targets"
  | "ticker_targets"
  | "ticker_targets_sum"
  | "cost_pending"
  | "above_ceiling"
  | "price_alert"
  | "watch_below_ceiling"
  | "watch_below_book"
  | "concentration"
  | "off_target"
  | "rebalance_due";

export type Alert = { kind: AlertKind; count: number };

/** Da mais importante para a menos: a ordem em que `portfolioAlerts` os encontra. */
const ORDER: readonly AlertKind[] = [
  "class_targets",
  "ticker_targets",
  "ticker_targets_sum",
  "concentration",
  "off_target",
  "rebalance_due",
  "price_alert",
  "cost_pending",
  "above_ceiling",
  "watch_below_ceiling",
  "watch_below_book",
];

/** Pedem para definir metas: em "Tudo", só quando nenhuma das moedas tem. */
const SETUP: readonly AlertKind[] = ["class_targets", "ticker_targets"];

/**
 * Os avisos das duas moedas juntos ("Tudo"). Metas e tetos são de cada moeda; a concentração
 * olha os pesos sobre a carteira inteira (`whole`, já em reais), como o cartão da Análise.
 */
export function allAlerts(
  input: Omit<Parameters<typeof portfolioAlerts>[0], "currency">,
  whole: Pick<Portfolio, "positions" | "classes">,
): Alert[] {
  const each = (["BRL", "USD"] as const).map((currency) =>
    portfolioAlerts({ ...input, limits: NO_LIMITS, currency }),
  );
  const over = concentration(whole.positions, whole.classes, "BRL", input.limits ?? NO_LIMITS);
  const concentrated = over.assets.length + over.classes.length;
  const found = new Map<AlertKind, number>();
  if (concentrated > 0) found.set("concentration", concentrated);
  for (const { kind, count } of each.flat()) {
    if (SETUP.includes(kind) && !each.every((list) => list.some((a) => SETUP.includes(a.kind)))) {
      continue;
    }
    // A revisão da carteira é uma só; o resto soma.
    found.set(kind, kind === "rebalance_due" ? 1 : (found.get(kind) ?? 0) + count);
  }
  if (found.has("class_targets")) found.delete("ticker_targets");
  if (found.has("class_targets")) found.set("class_targets", 1);
  if (found.has("ticker_targets")) found.set("ticker_targets", 1);
  return ORDER.flatMap((kind) => (found.has(kind) ? [{ kind, count: found.get(kind) ?? 0 }] : []));
}

const isNegative = (value: string) => compareDecimal(value, "0") < 0;

export function portfolioAlerts({
  positions: all,
  classes: allClasses,
  watch = [],
  tickerTargets = [],
  limits = NO_LIMITS,
  reminder = null,
  today = todayIso(),
  belowBook = 0,
  priceAlerts = [],
  currency,
}: {
  positions: Position[];
  classes: ClassSlice[];
  watch?: WatchItem[];
  tickerTargets?: TickerTarget[];
  limits?: Limits;
  /** Lembrete de rebalancear; nulo enquanto carrega ou sem lembrete. */
  reminder?: RebalanceReminder | null;
  today?: string;
  /** Acompanhados no P/VP máximo ou abaixo (só há balanço de ativos em reais). */
  belowBook?: number;
  /** Alertas de preço; contam os que chegaram. */
  priceAlerts?: PriceAlert[];
  currency: CurrencyCode;
}): Alert[] {
  const positions = all.filter((p) => p.currency === currency);
  const classes = allClasses.filter((c) => c.currency === currency);
  const alerts: Alert[] = [];
  if (!classes.some((c) => c.target_pct !== null)) {
    alerts.push({ kind: "class_targets", count: 1 });
  } else if (!positions.some((p) => p.target_pct !== null)) {
    alerts.push({ kind: "ticker_targets", count: 1 });
  }
  // Metas dos ativos que não somam 100% (um ativo mudou de classe, por exemplo).
  const held = [...new Set(positions.map(classKey))];
  const offSum = held.filter((c) => {
    const sum = tickerTargetsSum(tickerTargets, currency, c);
    return sum !== null && sum !== 10000;
  }).length;
  if (offSum > 0) alerts.push({ kind: "ticker_targets_sum", count: offSum });
  const over = concentration(positions, classes, currency, limits);
  const concentrated = over.assets.length + over.classes.length;
  if (concentrated > 0) alerts.push({ kind: "concentration", count: concentrated });
  const far = offTarget(classes, currency, reminder?.distance_points ?? null).length;
  if (far > 0) alerts.push({ kind: "off_target", count: far });
  if (reviewDue(reminder, today)) alerts.push({ kind: "rebalance_due", count: 1 });
  const arrived = priceAlerts.filter((a) => a.currency === currency && a.reached_on).length;
  if (arrived > 0) alerts.push({ kind: "price_alert", count: arrived });
  const pending = positions.filter((p) => p.cost_pending).length;
  if (pending > 0) alerts.push({ kind: "cost_pending", count: pending });
  const above = positions.filter(
    (p) => p.ceiling_gap_pct !== null && isNegative(p.ceiling_gap_pct),
  ).length;
  if (above > 0) alerts.push({ kind: "above_ceiling", count: above });
  // Quem já está na carteira aparece pelo preço teto da posição, não pela lista.
  const owned = new Set(all.map((p) => p.ticker));
  const cheap = watch.filter(
    (w) =>
      w.currency === currency &&
      !owned.has(w.ticker) &&
      w.ceiling_gap_pct !== null &&
      !isNegative(w.ceiling_gap_pct) &&
      // Cotação parada não avisa: o preço pode não ser mais esse.
      !isStaleQuote(w.quote_as_of, today),
  ).length;
  if (cheap > 0) alerts.push({ kind: "watch_below_ceiling", count: cheap });
  if (belowBook > 0 && currency === "BRL") {
    alerts.push({ kind: "watch_below_book", count: belowBook });
  }
  return alerts;
}

/**
 * Selo de preço no menu (plano 2026-12-11, 8.5): ativos da carteira com cotação no preço
 * teto que a pessoa definiu ou abaixo dele (o teto é o alerta dela). Mesma regra das
 * oportunidades da Análise. Cotação parada não conta: o preço pode não ser mais esse.
 */
export function belowCeiling(positions: Position[], today: string): Position[] {
  return positions.filter(
    (p) =>
      p.ceiling_gap_pct !== null &&
      !isNegative(p.ceiling_gap_pct) &&
      !isStaleQuote(p.quote_as_of, today),
  );
}

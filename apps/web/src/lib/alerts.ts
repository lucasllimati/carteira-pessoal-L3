/**
 * Avisos da visão geral: o que pede uma ação da pessoa agora, em ordem de importância,
 * só na moeda escolhida. Saldos desatualizados da renda fixa têm o aviso próprio
 * (`StaleBalances`).
 */
import { isStaleQuote } from "./stale-quotes";
import { compareDecimal } from "./analysis";
import type {
  AssetClass,
  ClassSlice,
  Position,
  RebalanceReminder,
  TickerTarget,
  WatchItem,
} from "./api";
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
  | "watch_below_ceiling"
  | "concentration"
  | "off_target"
  | "rebalance_due";

export type Alert = { kind: AlertKind; count: number };

const isNegative = (value: string) => compareDecimal(value, "0") < 0;

export function portfolioAlerts({
  positions: all,
  classes: allClasses,
  watch = [],
  tickerTargets = [],
  limits = NO_LIMITS,
  reminder = null,
  today = todayIso(),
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
  const held = [...new Set(positions.map((p) => p.asset_class))] as AssetClass[];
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

/**
 * Avisos da visão geral: o que pede uma ação da pessoa agora, em ordem de importância.
 * Saldos desatualizados da renda fixa têm o aviso próprio (`StaleBalances`).
 */
import { compareDecimal } from "./analysis";
import type { ClassSlice, Position, WatchItem } from "./api";

export type AlertKind =
  "class_targets" | "ticker_targets" | "cost_pending" | "above_ceiling" | "watch_below_ceiling";

export type Alert = { kind: AlertKind; count: number };

const isNegative = (value: string) => compareDecimal(value, "0") < 0;

export function portfolioAlerts(
  positions: Position[],
  classes: ClassSlice[],
  watch: WatchItem[],
): Alert[] {
  const alerts: Alert[] = [];
  if (!classes.some((c) => c.target_pct !== null)) {
    alerts.push({ kind: "class_targets", count: 1 });
  } else if (!positions.some((p) => p.target_pct !== null)) {
    alerts.push({ kind: "ticker_targets", count: 1 });
  }
  const pending = positions.filter((p) => p.cost_pending).length;
  if (pending > 0) alerts.push({ kind: "cost_pending", count: pending });
  const above = positions.filter(
    (p) => p.ceiling_gap_pct !== null && isNegative(p.ceiling_gap_pct),
  ).length;
  if (above > 0) alerts.push({ kind: "above_ceiling", count: above });
  const cheap = watch.filter(
    (w) => w.ceiling_gap_pct !== null && !isNegative(w.ceiling_gap_pct),
  ).length;
  if (cheap > 0) alerts.push({ kind: "watch_below_ceiling", count: cheap });
  return alerts;
}

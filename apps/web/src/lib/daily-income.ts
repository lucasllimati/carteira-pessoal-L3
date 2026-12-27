/**
 * Os proventos anunciados na B3 buscados sozinhos (ADR 0011), só com as cotações ligadas: uma
 * vez por dia, pessoa e carteira, na memória da aba. Entram como estimados, como no botão.
 */
import { syncAutoIncome } from "./api";
import { getActivePortfolio } from "./active-portfolio";
import { todayIso } from "./forms";
import type { AutoSyncResult } from "./income-auto";

let kept: { key: string; result: Promise<AutoSyncResult> } | null = null;

/** Mudou algum lançamento: a tela aberta precisa ler os proventos de novo. */
export const changedIncome = (result: AutoSyncResult) =>
  result.created + result.updated + result.removed + (result.dated ?? 0) > 0;

/** `null` quando a de hoje já rodou nesta aba. Falha ou resposta incompleta não conta. */
export function dailyIncome(email: string): Promise<AutoSyncResult> | null {
  const key = `${todayIso()}|${email}|${getActivePortfolio() ?? ""}`;
  if (kept?.key === key) return null;
  const mine = { key, result: syncAutoIncome() };
  kept = mine;
  const forget = () => {
    if (kept === mine) kept = null;
  };
  mine.result.then((result) => {
    if (result.failed.length > 0) forget();
  }, forget);
  return mine.result;
}

export function forgetDailyIncome(): void {
  kept = null;
}

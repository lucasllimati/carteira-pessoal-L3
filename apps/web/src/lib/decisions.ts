/** Diário de decisões: em que pé está cada uma e o que o conjunto mostra sobre o processo. */
import type { DecisionAction, PurchaseReason, Verdict } from "./api";

export const ACTION_LABEL: Record<DecisionAction, string> = {
  buy: "Compra",
  sell: "Venda",
  hold: "Manter",
};
export const ACTION_VERB: Record<DecisionAction, string> = {
  buy: "comprar",
  sell: "vender",
  hold: "manter",
};
export const VERDICT_LABEL: Record<Verdict, string> = {
  right: "Decidi bem",
  partly: "Em parte",
  wrong: "Decidi mal",
};

/** Esperando (o fim mais perto primeiro), para rever agora e o resto, da mais nova à antiga. */
export function decisionGroups(items: readonly PurchaseReason[], today: string) {
  return {
    waiting: items
      .filter((item) => item.state === "waiting")
      .sort((a, b) => (a.wait_until ?? "").localeCompare(b.wait_until ?? "")),
    due: items.filter((item) => item.state !== "waiting" && item.reread_on <= today),
    rest: items.filter((item) => item.state !== "waiting" && item.reread_on > today),
  };
}

export type DecisionStats = {
  total: number;
  reviewed: number;
  right: number;
  /** Do que foi feito depois de uma espera, quanto esperou até o fim. Desistir não conta. */
  waited: number;
  hadWait: number;
  dropped: number;
};

export function decisionStats(items: readonly PurchaseReason[]): DecisionStats {
  const decided = items.filter((item) => item.state === "done" && item.wait_until !== null);
  return {
    total: items.length,
    reviewed: items.filter((item) => item.verdict !== null).length,
    right: items.filter((item) => item.verdict === "right").length,
    waited: decided.filter((item) => item.bought_on >= (item.wait_until ?? "")).length,
    hadWait: decided.length,
    dropped: items.filter((item) => item.state === "dropped").length,
  };
}

/** Ativos que a pessoa tem e nenhum motivo de compra ou de manter escrito. */
export function withoutReason(tickers: readonly string[], items: readonly PurchaseReason[]) {
  const written = new Set(
    items
      .filter((item) => item.state === "done" && item.action !== "sell")
      .map((item) => item.ticker),
  );
  return [...new Set(tickers)].filter((ticker) => !written.has(ticker)).sort();
}

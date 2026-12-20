import type { AssetHistoryRow } from "./api";

const KIND: Record<AssetHistoryRow["kind"], string> = {
  buy: "Compra",
  sell: "Venda",
  split: "Desdobramento",
  reverse_split: "Grupamento",
  bonus: "Bonificação",
  subscription: "Subscrição",
  income: "Provento",
};

const INCOME: Record<string, string> = {
  dividendo: "Dividendo",
  jcp: "JCP",
  rendimento: "Rendimento",
};

const SOURCE: Record<AssetHistoryRow["source"], string> = {
  import: "importado",
  manual: "manual",
  note: "nota de corretagem",
  auto: "estimado",
};

/** "Compra", "JCP", "Desdobramento"... */
export function historyKindText(row: AssetHistoryRow): string {
  if (row.kind === "income") return INCOME[row.income_kind ?? ""] ?? KIND.income;
  return KIND[row.kind];
}

export function historySourceText(row: AssetHistoryRow): string {
  return SOURCE[row.source];
}

/** Provento cuja quantidade gravada difere da que a carteira tinha na data comparada. */
export function incomeMismatch(row: AssetHistoryRow): boolean {
  return (
    row.kind === "income" && row.quantity !== null && Number(row.quantity) !== Number(row.held)
  );
}

/** Negociações abrem o formulário; eventos e proventos, a tela onde se corrigem. */
export function fixLink(row: AssetHistoryRow): string | null {
  if (row.kind === "buy" || row.kind === "sell") return null;
  return row.kind === "income" ? "/proventos" : "/lancamentos#eventos";
}

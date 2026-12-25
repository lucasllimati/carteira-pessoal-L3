import type { AssetHistoryRow } from "./api";
import { subtractMoney, sumMoney } from "./decimal";

const KIND: Record<AssetHistoryRow["kind"], string> = {
  buy: "Compra",
  sell: "Venda",
  split: "Desdobramento",
  reverse_split: "Grupamento",
  bonus: "Bonificação",
  subscription: "Subscrição",
  amortization: "Amortização",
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
  if (row.kind === "income") {
    const label = INCOME[row.income_kind ?? ""] ?? KIND.income;
    return row.code ? `${label} de subscrição (${row.code})` : label;
  }
  return KIND[row.kind];
}

/** De onde a linha veio e, na compra ou venda, a corretora: "manual, Avenue". */
export function historySourceText(row: AssetHistoryRow): string {
  return row.institution ? `${SOURCE[row.source]}, ${row.institution}` : SOURCE[row.source];
}

/**
 * Provento cuja quantidade gravada difere da que a carteira tinha na data comparada. Como na
 * API (`issues.py`), em reais a fração de uma bonificação fora de um dos lados não conta.
 */
export function incomeMismatch(row: AssetHistoryRow): boolean {
  if (row.kind !== "income" || row.quantity === null) return false;
  const paid = Number(row.quantity);
  const held = Number(row.held);
  if (paid === held) return false;
  const whole = Math.trunc(held);
  const onlyFraction =
    row.currency === "BRL" &&
    whole > 0 &&
    Math.trunc(paid) === whole &&
    (paid === whole || held === whole);
  return !onlyFraction;
}

/** Como a linha se chama no "Editar": "compra", "venda", "provento", "desdobramento"... */
export function editNoun(row: AssetHistoryRow): string {
  return row.kind === "income" ? "provento" : KIND[row.kind].toLowerCase();
}

/** O que o "Editar" de uma linha abre: o formulário de compra e venda, o de provento ou o de evento. */
export type EditKind = "trade" | "income" | "event";

export function editKind(row: AssetHistoryRow): EditKind {
  if (row.kind === "buy" || row.kind === "sell") return "trade";
  return row.kind === "income" ? "income" : "event";
}

/** Os botões de filtro do histórico; "event" junta tudo que não é negociação nem provento. */
export type HistoryFilter = "all" | "buy" | "sell" | "subscription" | "event" | "income";
export const HISTORY_FILTERS: { value: HistoryFilter; label: string }[] = [
  { value: "all", label: "Tudo" },
  { value: "buy", label: "Compras" },
  { value: "sell", label: "Vendas" },
  { value: "subscription", label: "Subscrições" },
  { value: "event", label: "Outros eventos" },
  { value: "income", label: "Proventos" },
];

export function historyGroup(row: AssetHistoryRow): Exclude<HistoryFilter, "all"> {
  switch (row.kind) {
    case "split":
    case "reverse_split":
    case "bonus":
    case "amortization":
      return "event";
    default:
      return row.kind;
  }
}

export function countHistory(rows: AssetHistoryRow[]): Record<HistoryFilter, number> {
  const counts: Record<HistoryFilter, number> = {
    all: rows.length,
    buy: 0,
    sell: 0,
    subscription: 0,
    event: 0,
    income: 0,
  };
  for (const row of rows) counts[historyGroup(row)] += 1;
  return counts;
}

export function filterHistory(rows: AssetHistoryRow[], filter: HistoryFilter): AssetHistoryRow[] {
  return filter === "all" ? rows : rows.filter((row) => historyGroup(row) === filter);
}

/**
 * Quanto saiu ou entrou de fato numa compra ou venda: o valor bruto mais os custos na
 * compra, menos os custos na venda. Null fora das negociações ou sem valor.
 */
export function tradeTotal(row: AssetHistoryRow): string | null {
  if ((row.kind !== "buy" && row.kind !== "sell") || row.amount === null) return null;
  const fees = row.fees ?? "0.00";
  return row.kind === "buy" ? sumMoney([row.amount, fees]) : subtractMoney(row.amount, fees);
}

/** Custos de todas as compras e vendas da lista (o que a pessoa pagou de taxas no ativo). */
export function totalFees(rows: AssetHistoryRow[]): string {
  return sumMoney(
    rows
      .filter((row) => (row.kind === "buy" || row.kind === "sell") && row.fees !== null)
      .map((row) => row.fees!),
  );
}

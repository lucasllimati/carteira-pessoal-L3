/**
 * Finanças (ADR 0014): contas mudadas de mês, barras do resumo e textos. Sem conta com
 * `number`: valores chegam como string decimal e as somas são em centavos (`decimal.ts`).
 */
import type { CurrencyCode } from "./format";
import { progressPercent, subtractMoney, sumMoney } from "./decimal";

export type FinanceCategory = {
  id: string;
  kind: "expense" | "income";
  name: string;
  fallback: boolean;
};

export type CategoryTotal = {
  category_id: string | null;
  kind: "expense" | "income";
  currency: CurrencyCode;
  total: string;
  count: number;
};

export type CategoryBar = {
  key: string;
  label: string;
  total: string;
  count: number;
  /** Largura da barra (0–100) em relação ao maior total do grupo. */
  width: number;
};

export const INSTITUTIONS: { value: string; label: string }[] = [
  { value: "inter", label: "Inter" },
  { value: "nubank", label: "Nubank" },
  { value: "bradesco", label: "Bradesco" },
  { value: "itau", label: "Itaú" },
  { value: "mercado_pago", label: "Mercado Pago" },
  { value: "caixa", label: "Caixa" },
  { value: "xp", label: "XP" },
  { value: "rico", label: "Rico" },
  { value: "amex", label: "Amex" },
  { value: "porto_seguro", label: "Porto Seguro" },
  { value: "outra", label: "Outra" },
];

export const ACCOUNT_KINDS: { value: string; label: string }[] = [
  { value: "checking", label: "Conta corrente ou de pagamento" },
  { value: "savings", label: "Poupança" },
  { value: "cash", label: "Dinheiro" },
  { value: "credit_card", label: "Cartão de crédito" },
];

/** Situação da fatura em palavras (nunca só cor). */
export const INVOICE_STATUS: Record<string, string> = {
  open: "Aberta",
  closed: "Fechada",
  paid: "Paga",
  overdue: "Vencida",
};

/** Quanto falta pagar da fatura (nunca negativo). */
export function invoiceRemaining(total: string, paid: string): string {
  const rest = subtractMoney(total, paid);
  return rest.startsWith("-") ? "0.00" : rest;
}

export function institutionLabel(value: string): string {
  return INSTITUTIONS.find((item) => item.value === value)?.label ?? "Outra";
}

/** "2026-11" + 1 → "2026-12"; −1 em janeiro volta para dezembro do ano anterior. */
export function shiftMonth(month: string, delta: number): string {
  const [year, value] = month.split("-").map(Number);
  const index = year * 12 + (value - 1) + delta;
  const next = Math.floor(index / 12);
  return `${next}-${String((index % 12) + 1).padStart(2, "0")}`;
}

export function currentMonth(now: Date = new Date()): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

/**
 * Barras do resumo: um tipo (gasto ou receita) numa moeda, do maior para o menor; "Sem
 * categoria" sempre no fim. Totais negativos (estorno maior que o gasto) ficam com barra
 * vazia, mas aparecem com o valor.
 */
export function categoryBars(
  totals: CategoryTotal[],
  categories: FinanceCategory[],
  kind: "expense" | "income",
  currency: CurrencyCode,
): CategoryBar[] {
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const rows = totals.filter((t) => t.kind === kind && t.currency === currency);
  const max = rows.reduce(
    (best, row) => (subtractMoney(row.total, best).startsWith("-") ? best : row.total),
    "0.00",
  );
  const bars = rows.map((row) => ({
    key: row.category_id ?? "none",
    label: row.category_id ? (names.get(row.category_id) ?? "Categoria apagada") : "Sem categoria",
    total: row.total,
    count: row.count,
    width: progressPercent(row.total, max),
  }));
  const named = bars.filter((bar) => bar.key !== "none");
  const none = bars.filter((bar) => bar.key === "none");
  return [...named.sort((a, b) => b.width - a.width || a.label.localeCompare(b.label)), ...none];
}

/** Total de um grupo de barras (string decimal). */
export function barsTotal(bars: CategoryBar[]): string {
  return sumMoney(bars.map((bar) => bar.total));
}

/** Diferença entre o saldo calculado e o do banco (null quando não há o do banco). */
export function balanceGap(balance: string, bank: string | null): string | null {
  if (bank === null) return null;
  const gap = subtractMoney(balance, bank);
  return /^-?0\.00$/.test(gap) ? null : gap;
}

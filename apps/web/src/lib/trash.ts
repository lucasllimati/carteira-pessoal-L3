import type { TrashItem } from "./api";
import { count } from "./plural";

const INCOME: Record<string, string> = {
  dividendo: "Dividendo",
  jcp: "JCP",
  rendimento: "Rendimento",
  outro: "Provento",
};

/** O que o item é: "Compra", "JCP", "Investimento", "Lançamento de Finanças". */
export function trashKind(item: Pick<TrashItem, "kind" | "side" | "count">): string {
  if (item.kind === "trade") {
    if (item.count > 1) return "Compras e vendas";
    return item.side === "sell" ? "Venda" : "Compra";
  }
  if (item.kind === "income") return INCOME[item.side ?? ""] ?? "Provento";
  return item.kind === "holding" ? "Investimento" : "Lançamento de Finanças";
}

/** Nome para a lista; vários de uma vez mostram o primeiro e quantos mais. */
export function trashName(item: Pick<TrashItem, "name" | "count">): string {
  return item.count > 1 ? `${item.name} e mais ${item.count - 1}` : item.name;
}

/** Quanto falta para sumir: "sai hoje", "mais 12 dias". */
export function trashDaysLeft(until: string, now: Date): string {
  const days = Math.floor((new Date(until).getTime() - now.getTime()) / 86_400_000);
  return days < 1 ? "sai hoje" : `mais ${count(days, "dia", "dias")}`;
}

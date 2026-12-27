/** Contas de Finanças por tipo: o nome curto, o filtro e a ordem na lista. */
import type { FinanceAccount } from "./api";

type Kind = FinanceAccount["kind"];
export type KindFilter = Kind | "all";

const KINDS: { kind: Kind; one: string; many: string }[] = [
  { kind: "checking", one: "Conta", many: "Contas" },
  { kind: "savings", one: "Poupança", many: "Poupança" },
  { kind: "credit_card", one: "Cartão de crédito", many: "Cartões" },
  { kind: "cash", one: "Dinheiro", many: "Dinheiro" },
];

export const kindName = (kind: Kind) => KINDS.find((item) => item.kind === kind)?.one ?? "Conta";

/** "Cartão de crédito · final 1234": para saber qual é qual quando o banco se repete. */
export const accountHint = (account: Pick<FinanceAccount, "kind" | "last4">) =>
  kindName(account.kind) + (account.last4 ? ` · final ${account.last4}` : "");

/** Os tipos presentes, com quantos há de cada. Um tipo só não pede filtro: lista vazia. */
export function kindOptions(accounts: Pick<FinanceAccount, "kind">[]) {
  const present = KINDS.map(({ kind, many }) => ({
    value: kind as KindFilter,
    label: many,
    count: accounts.filter((account) => account.kind === kind).length,
  })).filter((option) => option.count > 0);
  if (present.length < 2) return [];
  return [{ value: "all" as KindFilter, label: "Todas", count: accounts.length }, ...present];
}

/** Por tipo e, dentro dele, por nome. */
export function byKindAndName(
  a: Pick<FinanceAccount, "kind" | "name">,
  b: Pick<FinanceAccount, "kind" | "name">,
): number {
  const at = (kind: Kind) => KINDS.findIndex((item) => item.kind === kind);
  return at(a.kind) - at(b.kind) || a.name.localeCompare(b.name, "pt-BR");
}

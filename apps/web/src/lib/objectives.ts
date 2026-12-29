/** Objetivos com nome: o que já há (guardado ou saldo da conta ligada) e o ritmo. */
import type { Objective } from "./api";
import { sumMoney, toCents } from "./decimal";
import { parseDecimalInput } from "./forms";
import { goalProgress } from "./goals";

/** Contas e caixinhas que contam em mais de um objetivo: o saldo aparece inteiro em cada um. */
export function sharedAccounts(objectives: Objective[]): Set<string> {
  const seen = new Set<string>();
  const shared = new Set<string>();
  for (const { account_id, holding_id } of objectives) {
    const source = account_id ?? holding_id;
    if (source === null) continue;
    (seen.has(source) ? shared : seen).add(source);
  }
  return shared;
}

export function objectiveView(
  objective: Objective,
  accounts: { id: string; name: string; balance: string }[],
  today: string,
) {
  const linked = accounts.find((a) => a.id === objective.account_id);
  // Ligado a uma conta que não veio (falha ao carregar): melhor dizer que não sabe.
  const unknown = objective.account_id !== null && linked === undefined;
  const raw = linked ? linked.balance : objective.saved;
  const current = raw.startsWith("-") ? "0.00" : raw;
  return {
    ...goalProgress(current, objective.target, objective.target_month, today),
    current,
    account: linked?.name ?? objective.box,
    unknown,
  };
}

/** Soma o que a pessoa guardou agora ao já guardado; null se o valor digitado não vale. */
export function addSaved(saved: string, typed: string): string | null {
  const extra = parseDecimalInput(typed, 2);
  if (extra === null || extra.startsWith("-") || toCents(extra) === BigInt(0)) return null;
  return sumMoney([saved, extra]);
}

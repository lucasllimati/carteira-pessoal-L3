/** Objetivos com nome: o que já há (guardado ou saldo da conta ligada) e o ritmo. */
import type { Objective } from "./api";
import { goalProgress } from "./goals";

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
    account: linked?.name ?? null,
    unknown,
  };
}

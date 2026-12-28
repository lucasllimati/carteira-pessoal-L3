/** O que cada entrada do mês pagou, por escrito, e a ordem das rendas (ADR 0052). */
import type { FinanceTransaction, Funding, FundingFlow } from "./api";
import { sumMoney } from "./decimal";
import { entryOf } from "./entry-name";

export type Paid = { key: string; name: string; amount: string; chosen: boolean };
export type SourceUse = {
  key: string;
  name: string;
  /** Vazia para o que a pessoa já tinha. */
  date: string | null;
  total: string;
  paid: Paid[];
  spent: string;
  stored: string;
  left: string;
};

const ALREADY = "O que você já tinha";

export function sourceName(
  flow: FundingFlow,
  byId: ReadonlyMap<string, FinanceTransaction>,
): string {
  const found = flow.source_id ? byId.get(flow.source_id) : undefined;
  if (!found) return ALREADY;
  const { name } = entryOf(found);
  return flow.source === "before" ? `${name}, do mês anterior` : name;
}

/** Na ordem em que o dinheiro foi usado: resgates, rendas e, por último, o que já tinha. */
export function sourceUses(funding: Pick<Funding, "flows" | "transactions">): SourceUse[] {
  const byId = new Map(funding.transactions.map((t) => [t.id, t]));
  const groups = new Map<string, FundingFlow[]>();
  for (const flow of funding.flows) {
    const key = flow.source_id ?? "before";
    groups.set(key, [...(groups.get(key) ?? []), flow]);
  }
  const sum = (flows: FundingFlow[], target: FundingFlow["target"]) =>
    sumMoney(flows.filter((f) => f.target === target).map((f) => f.amount));
  const place = (use: SourceUse) =>
    groups.get(use.key)?.[0].source === "before"
      ? 2
      : groups.get(use.key)?.[0].source === "taken"
        ? 0
        : 1;
  return [...groups]
    .map(([key, flows]) => ({
      key,
      name: sourceName(flows[0], byId),
      date: byId.get(key)?.posted_on ?? null,
      total: sumMoney(flows.map((f) => f.amount)),
      paid: flows.flatMap((f, i) => {
        const target = f.target_id ? byId.get(f.target_id) : undefined;
        if (!target || f.target === "stored") return [];
        const { name } = entryOf(target);
        return [
          {
            key: `${f.target_id}-${i}`,
            name: f.target === "left" ? `${name}, do mês seguinte` : name,
            amount: f.amount,
            chosen: f.chosen,
          },
        ];
      }),
      spent: sum(flows, "expense"),
      stored: sum(flows, "stored"),
      left: sum(flows, "left"),
    }))
    .sort((a, b) => place(a) - place(b));
}

/** Troca de lugar com o vizinho, entre as que aparecem; as outras ficam onde estão. */
export function moveInOrder(order: string[], shown: string[], id: string, step: -1 | 1): string[] {
  const at = shown.indexOf(id);
  const other = shown[at + step];
  if (at < 0 || other === undefined) return order;
  return order.map((item) => (item === id ? other : item === other ? id : item));
}

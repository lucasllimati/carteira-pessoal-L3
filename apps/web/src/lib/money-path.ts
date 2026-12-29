/** Os nós do caminho do dinheiro: de onde veio e para onde foi, em centavos (ADR 0052). */
import type { Funding, FundingFlow } from "./api";
import { fromCents } from "./decimal";

export type PathNode = {
  key: string;
  label: string;
  total: string;
  /** Categoria (ou `none`) que abre os lançamentos; sem isto, o nó não abre nada. */
  category?: string;
  kind: "income" | "expense" | "left";
};

const ZERO = BigInt(0);
export const MAX_FROM = 4;
export const MAX_TO = 7;

/** No lugar da categoria: o dinheiro que alguém devolveu e a pessoa ligou ao gasto. */
export const REFUNDS = "refunds";

/** O caminho inteiro: as devoluções primeiro, e depois a parte da pessoa. */
export const withRefunds = ({
  flows,
  returned,
}: Pick<Funding, "flows" | "returned">): FundingFlow[] => [
  ...returned.map((item): FundingFlow => ({
    source: "income",
    source_id: item.income_id,
    source_category_id: REFUNDS,
    target: "expense",
    target_id: item.expense_id,
    target_category_id: item.category_id,
    amount: item.amount,
    chosen: true,
  })),
  ...flows,
];

export type Side = { key: string; category?: string; label: string; kind: PathNode["kind"] };

export function sourceOf(flow: FundingFlow, names: ReadonlyMap<string, string>): Side {
  if (flow.source === "before")
    return { key: "before", label: "O que você já tinha", kind: "left" };
  if (flow.source_category_id === REFUNDS)
    return { key: REFUNDS, label: "Reembolsos", kind: "income" };
  const category = flow.source_category_id ?? "none";
  return {
    key: `${flow.source}-${category}`,
    category,
    label: names.get(category) ?? (category === "none" ? "Sem categoria" : "Categoria apagada"),
    kind: flow.source === "income" ? "income" : "left",
  };
}

export function targetOf(flow: FundingFlow, names: ReadonlyMap<string, string>): Side {
  if (flow.target === "left") return { key: "left", label: "Ficou na conta", kind: "left" };
  const category = flow.target_category_id ?? "none";
  return {
    key: `${flow.target}-${category}`,
    category,
    label: names.get(category) ?? (category === "none" ? "Sem categoria" : "Categoria apagada"),
    kind: flow.target === "expense" ? "expense" : "left",
  };
}

type Sum = Side & { cents: bigint };

/** Soma por nó; dos do tipo `folds`, os menores que passam de `max` viram um só. */
export function nodesOf(
  sides: { side: Side; cents: bigint }[],
  folds: PathNode["kind"],
  max: number,
): { nodes: PathNode[]; at: (key: string) => number } {
  const sums = new Map<string, Sum>();
  for (const { side, cents } of sides)
    sums.set(side.key, { ...side, cents: (sums.get(side.key)?.cents ?? ZERO) + cents });
  const main = [...sums.values()]
    .filter((sum) => sum.kind === folds)
    // As rendas ficam na ordem de gastar, que é a da API; os gastos, do maior para o menor.
    .sort((a, b) => (folds === "income" ? 0 : a.cents < b.cents ? 1 : a.cents > b.cents ? -1 : 0));
  const kept = main.length > max ? main.slice(0, max - 1) : main;
  const rest = main.slice(kept.length);
  const others = [...sums.values()].filter((sum) => sum.kind !== folds);
  // O que ficou na conta e o que já tinha vêm sempre por último.
  others.sort((a, b) => Number(a.category === undefined) - Number(b.category === undefined));
  const folded: Sum[] =
    rest.length === 0
      ? []
      : [
          {
            key: "rest",
            label: `Outras ${rest.length}`,
            kind: folds,
            cents: rest.reduce((sum, row) => sum + row.cents, ZERO),
          },
        ];
  const all = [...kept, ...folded, ...others];
  const inRest = new Set(rest.map((row) => row.key));
  return {
    nodes: all.map(({ cents, ...node }) => ({ ...node, total: fromCents(cents) })),
    at: (key) => all.findIndex((node) => node.key === (inRest.has(key) ? "rest" : key)),
  };
}

/** Sem renda nem retirada, ou sem gasto nem guardado, não há caminho a mostrar. */
export const hasPath = (flows: readonly FundingFlow[]) =>
  flows.some((f) => f.source !== "before") && flows.some((f) => f.target !== "left");

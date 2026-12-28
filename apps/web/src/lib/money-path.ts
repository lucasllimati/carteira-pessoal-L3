/** O caminho do dinheiro no mês: que entrada pagou o quê, em centavos (ADR 0052). */
import type { FundingFlow } from "./api";
import { fromCents, toCents } from "./decimal";

export type PathNode = {
  key: string;
  label: string;
  total: string;
  /** Categoria (ou `none`) que abre os lançamentos; sem isto, o nó não abre nada. */
  category?: string;
  kind: "income" | "expense" | "left";
};
/** Uma faixa: do nó `from` para o nó `to` (posições nas listas). */
export type PathLink = { from: number; to: number; total: string };
export type MoneyPath = { from: PathNode[]; to: PathNode[]; links: PathLink[]; total: string };

const ZERO = BigInt(0);
const MAX_FROM = 4;
const MAX_TO = 7;

type Side = { key: string; category?: string; label: string; kind: PathNode["kind"] };

function sourceOf(flow: FundingFlow, names: ReadonlyMap<string, string>): Side {
  if (flow.source === "before")
    return { key: "before", label: "O que você já tinha", kind: "left" };
  const category = flow.source_category_id ?? "none";
  return {
    key: `${flow.source}-${category}`,
    category,
    label: names.get(category) ?? (category === "none" ? "Sem categoria" : "Categoria apagada"),
    kind: flow.source === "income" ? "income" : "left",
  };
}

function targetOf(flow: FundingFlow, names: ReadonlyMap<string, string>): Side {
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
function nodesOf(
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

/**
 * Os dois lados somam o mesmo: o que faltou veio do que a pessoa já tinha; o que sobrou, fica.
 * Sem renda nem retirada, ou sem gasto nem guardado, não há caminho a mostrar.
 */
export function moneyPath(
  flows: FundingFlow[],
  names: ReadonlyMap<string, string>,
): MoneyPath | null {
  if (flows.every((f) => f.source === "before") || flows.every((f) => f.target === "left"))
    return null;
  const rows = flows.map((flow) => ({
    source: sourceOf(flow, names),
    target: targetOf(flow, names),
    cents: toCents(flow.amount),
  }));
  const from = nodesOf(
    rows.map(({ source, cents }) => ({ side: source, cents })),
    "income",
    MAX_FROM,
  );
  const to = nodesOf(
    rows.map(({ target, cents }) => ({ side: target, cents })),
    "expense",
    MAX_TO,
  );
  const sums = new Map<string, bigint>();
  for (const { source, target, cents } of rows) {
    const key = `${from.at(source.key)}:${to.at(target.key)}`;
    sums.set(key, (sums.get(key) ?? ZERO) + cents);
  }
  const links = [...sums].map(([key, cents]) => {
    const [a, b] = key.split(":").map(Number);
    return { from: a, to: b, total: fromCents(cents) };
  });
  return {
    from: from.nodes,
    to: to.nodes,
    links: links.sort((a, b) => a.from - b.from || a.to - b.to),
    total: fromCents(rows.reduce((sum, row) => sum + row.cents, ZERO)),
  };
}

export type Band = { top: number; size: number; center: number };
/** Uma faixa em px: onde começa de cada lado e a grossura. */
export type Ribbon = { from: number; to: number; start: number; end: number; size: number };
/** Altura que cabe o nome e o valor de um nó. */
const SLOT = 40;
const FLOW = 200;

/** Onde cada nó e cada faixa ficam (px): a grossura segue o valor, e o texto nunca se encosta. */
export function pathLayout(path: MoneyPath): {
  height: number;
  from: Band[];
  to: Band[];
  ribbons: Ribbon[];
} {
  const whole = Number(toCents(path.total));
  const px = (total: string) => (Number(toCents(total)) / whole) * FLOW;
  const size = (node: PathNode) => Math.max(2, px(node.total));
  const slot = (node: PathNode) => Math.max(SLOT, size(node) + 6);
  const tall = (nodes: PathNode[]) => nodes.reduce((sum, node) => sum + slot(node), 0);
  const height = Math.max(tall(path.from), tall(path.to), FLOW);
  const place = (nodes: PathNode[]): Band[] => {
    let y = (height - tall(nodes)) / 2;
    return nodes.map((node) => {
      const center = y + slot(node) / 2;
      y += slot(node);
      return { size: size(node), center, top: center - size(node) / 2 };
    });
  };
  const from = place(path.from);
  const to = place(path.to);
  const left = from.map((band) => band.top);
  const right = to.map((band) => band.top);
  const ribbons = path.links.map((link) => {
    const thick = px(link.total);
    const ribbon = {
      from: link.from,
      to: link.to,
      start: left[link.from],
      end: right[link.to],
      size: Math.max(1, thick),
    };
    left[link.from] += thick;
    right[link.to] += thick;
    return ribbon;
  });
  return { height, from, to, ribbons };
}

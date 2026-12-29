/**
 * O caminho do dinheiro que se abre a cada toque: entrada, categoria, subcategoria e lançamento.
 * Cada coluna reparte o que foi escolhido na anterior, em centavos.
 */
import type { FinanceTransaction, FundingFlow } from "./api";
import { fromCents, toCents } from "./decimal";
import { entryOf } from "./entry-name";
import {
  MAX_FROM,
  MAX_TO,
  nodesOf,
  type PathNode,
  type Side,
  sourceOf,
  targetOf,
} from "./money-path";

export type Level = "from" | "to" | "sub" | "entry";
/** O que está aberto em cada nível; `wide`, as colunas sem "Outras". */
export type Choice = { from?: string; to?: string; sub?: string; wide: readonly Level[] };
export type TreeLink = {
  from: number;
  to: number;
  total: string;
  /** Falso quando outro nó está escolhido: a faixa fica apagada. */
  on: boolean;
};
export type Column = { level: Level; nodes: PathNode[]; total: string; chosen?: string };
/** `links[i]` liga a coluna `i` à `i + 1`. */
export type MoneyTree = { columns: Column[]; links: TreeLink[][] };

const ZERO = BigInt(0);
export const NO_CHOICE: Choice = { wide: [] };
const ORDER: readonly Level[] = ["from", "to", "sub", "entry"];

export type TreeData = {
  flows: readonly FundingFlow[];
  transactions: readonly FinanceTransaction[];
  categories: ReadonlyMap<string, string>;
  subcategories: ReadonlyMap<string, string>;
};
type Row = { flow: FundingFlow; from: Side; to: Side; cents: bigint };

/** Fecha tudo o que vem depois do nível tocado; tocar de novo no mesmo nó volta. */
export function choose(choice: Choice, level: "from" | "to" | "sub", key: string): Choice {
  const next: Choice = {
    wide: choice.wide.filter((l) => ORDER.indexOf(l) <= ORDER.indexOf(level)),
  };
  if (level !== "from" && choice.from !== undefined) next.from = choice.from;
  if (level === "sub") next.to = choice.to;
  if (choice[level] !== key) next[level] = key;
  return next;
}

export function moneyTree(data: TreeData, choice: Choice): MoneyTree {
  const byId = new Map(data.transactions.map((t) => [t.id, t]));
  const rows: Row[] = data.flows.map((flow) => ({
    flow,
    from: sourceOf(flow, data.categories),
    to: targetOf(flow, data.categories),
    cents: toCents(flow.amount),
  }));
  const limit = (level: Level, max: number) => (choice.wide.includes(level) ? Infinity : max);
  const column = (
    level: Level,
    list: Row[],
    sideOf: (row: Row) => Side,
    folds: PathNode["kind"],
    max: number,
  ) => {
    const { nodes, at } = nodesOf(
      list.map((row) => ({ side: sideOf(row), cents: row.cents })),
      folds,
      limit(level, max),
    );
    const total = fromCents(list.reduce((sum, row) => sum + row.cents, ZERO));
    return { column: { level, nodes, total, chosen: undefined } as Column, at };
  };

  const first = column("from", rows, (r) => r.from, "income", MAX_FROM);
  const paid = choice.from === undefined ? rows : rows.filter((r) => r.from.key === choice.from);
  const second = column("to", paid, (r) => r.to, "expense", MAX_TO);
  first.column.chosen = choice.from;
  second.column.chosen = choice.to;
  const sums = new Map<string, bigint>();
  for (const row of paid) {
    const key = `${first.at(row.from.key)}:${second.at(row.to.key)}`;
    sums.set(key, (sums.get(key) ?? ZERO) + row.cents);
  }
  const target = choice.to === undefined ? -1 : second.at(choice.to);
  const tree: MoneyTree = {
    columns: [first.column, second.column],
    links: [
      [...sums]
        .map(([key, cents]) => {
          const [from, to] = key.split(":").map(Number);
          return { from, to, total: fromCents(cents), on: target < 0 || to === target };
        })
        .sort((a, b) => a.from - b.from || a.to - b.to),
    ],
  };
  const inside = paid.filter((r) => r.to.key === choice.to);
  if (inside.length === 0 || inside[0].flow.target === "left") return tree;

  const kind = inside[0].to.kind;
  const subOf = (row: Row): Side => {
    const id = subcategoryOf(row, byId);
    const label = id === null ? undefined : data.subcategories.get(id);
    return label === undefined
      ? { key: "none", label: "Sem subcategoria", kind, category: "none" }
      : { key: id as string, label, kind, category: id as string };
  };
  const entryOfRow = (row: Row): Side => {
    const found = row.flow.target_id ? byId.get(row.flow.target_id) : undefined;
    return {
      key: found?.id ?? "gone",
      label: found ? entryOf(found).name : "Outros lançamentos",
      kind,
      category: found?.id,
    };
  };
  const fan = (from: number, nodes: PathNode[]): TreeLink[] =>
    nodes.map((node, to) => ({ from, to, total: node.total, on: true }));

  let open = inside;
  let parent = target;
  // Sem nenhuma subcategoria, a coluna só repetiria a categoria: vai direto aos lançamentos.
  if (inside.some((row) => subOf(row).key !== "none")) {
    const third = column("sub", inside, subOf, kind, MAX_TO);
    third.column.chosen = choice.sub;
    tree.columns.push(third.column);
    const links = fan(target, third.column.nodes);
    tree.links.push(links);
    if (choice.sub === undefined) return tree;
    open = inside.filter((row) => subOf(row).key === choice.sub);
    if (open.length === 0) return tree;
    parent = third.at(choice.sub);
    for (const link of links) link.on = link.to === parent;
  }
  const last = column("entry", open, entryOfRow, kind, MAX_TO);
  tree.columns.push(last.column);
  tree.links.push(fan(parent, last.column.nodes));
  return tree;
}

/** A subcategoria da parte do lançamento que está nesta categoria. */
function subcategoryOf({ flow }: Row, byId: ReadonlyMap<string, FinanceTransaction>) {
  const entry = flow.target_id ? byId.get(flow.target_id) : undefined;
  if (!entry) return null;
  if (entry.category_id === flow.target_category_id) return entry.subcategory_id;
  return entry.parts.find((p) => p.category_id === flow.target_category_id)?.subcategory_id ?? null;
}

export type Band = { top: number; size: number; center: number };
/** Uma faixa em px. As duas pontas têm a grossura de cada coluna: ao abrir, ela se alarga. */
export type Ribbon = TreeLink & { start: number; startSize: number; end: number; endSize: number };
/** Altura que cabe o nome e o valor de um nó. */
const SLOT = 44;
const FLOW = 220;

/** Onde cada nó e cada faixa ficam: a grossura segue o valor, e o texto nunca se encosta. */
export function treeLayout(tree: MoneyTree): {
  height: number;
  bands: Band[][];
  ribbons: Ribbon[][];
} {
  const px = (value: string, column: Column) =>
    (Number(toCents(value)) / Math.max(1, Number(toCents(column.total)))) * FLOW;
  const size = (node: PathNode, column: Column) => Math.max(2, px(node.total, column));
  const slot = (node: PathNode, column: Column) => Math.max(SLOT, size(node, column) + 6);
  const tall = (column: Column) => column.nodes.reduce((sum, n) => sum + slot(n, column), 0);
  const height = Math.max(FLOW, ...tree.columns.map(tall));
  const bands = tree.columns.map((column) => {
    let y = (height - tall(column)) / 2;
    return column.nodes.map((node) => {
      const center = y + slot(node, column) / 2;
      y += slot(node, column);
      return { size: size(node, column), center, top: center - size(node, column) / 2 };
    });
  });
  const ribbons = tree.links.map((links, i) => {
    const [a, b] = [tree.columns[i], tree.columns[i + 1]];
    const left = bands[i].map((band) => band.top);
    const right = bands[i + 1].map((band) => band.top);
    // Com um nó aberto, as faixas dele somam a barra inteira do lado de lá.
    return links.map((link) => {
      const [startSize, endSize] = [px(link.total, a), px(link.total, b)];
      const ribbon = {
        ...link,
        start: left[link.from],
        end: right[link.to],
        startSize: Math.max(1, startSize),
        endSize: Math.max(1, endSize),
      };
      left[link.from] += startSize;
      right[link.to] += endSize;
      return ribbon;
    });
  });
  return { height, bands, ribbons };
}

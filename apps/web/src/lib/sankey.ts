/**
 * O caminho do dinheiro no diagrama da Distribuição: tipo → setor (ou segmento) → ativo, cada
 * faixa do tamanho do que vale. Os valores escritos somam em centavos; `number` só desenha.
 */
import { sumMoney, toCents } from "./decimal";
import { type DistributionInput, holdingLabel, positionLabel } from "./distribution";
import { toChartNumber } from "./format";
import { type Classed, classKey } from "./class-key";
import { positionValue } from "./weights";

export type SankeyMiddle = "setor" | "segmento";
export type SankeyNode = {
  key: string;
  label: string;
  amount: string;
  /** Posição e altura, de 0 a 100. */
  top: number;
  height: number;
  /** A classe de quem veio, para a cor; `null` quando mistura mais de uma. */
  item: Classed | null;
};
export type SankeyLink = {
  key: string;
  from: { top: number; bottom: number };
  to: { top: number; bottom: number };
  item: Classed;
};
export type Sankey = { levels: SankeyNode[][]; links: SankeyLink[][] };

type Path = { labels: string[]; amount: string; item: Classed };

const OTHERS = "Outros";
/** Mais que isso num nível não se lê: o resto vira "Outros". */
const MAX_NODES = 10;
const GAP = 2;

function pathsOf(input: Omit<DistributionInput, "dimension">, middle: SankeyMiddle): Path[] {
  const only = input.assetClass ?? null;
  const inView = (item: Classed) => only === null || classKey(item) === only;
  const positions = input.positions
    .filter((p) => p.currency === input.currency && inView(p))
    .map((p) => ({
      labels: (["classe", middle, "ativo"] as const).map((dimension) =>
        positionLabel(p, dimension, input.profiles[p.ticker]),
      ),
      amount: positionValue(p),
      item: p,
    }));
  const holdings = input.holdings
    .filter((h) => h.currency === input.currency && !h.is_emergency_reserve && !h.closed)
    .filter(inView)
    .map((h) => ({
      labels: (["classe", middle, "ativo"] as const).map((d) => holdingLabel(h, d)),
      amount: h.current_value,
      item: h,
    }));
  return [...positions, ...holdings].filter((p) => toCents(p.amount) > BigInt(0));
}

/** Junta em "Outros" quem passa do limite do nível. */
function folded(paths: Path[], level: number): Path[] {
  const totals = new Map<string, number>();
  for (const p of paths)
    totals.set(p.labels[level], (totals.get(p.labels[level]) ?? 0) + toChartNumber(p.amount));
  if (totals.size <= MAX_NODES) return paths;
  const kept = new Set(
    [...totals.entries()]
      .sort((a, b) => b[1] - a[1])
      .slice(0, MAX_NODES - 1)
      .map(([label]) => label),
  );
  return paths.map((p) =>
    kept.has(p.labels[level])
      ? p
      : { ...p, labels: p.labels.map((label, i) => (i === level ? OTHERS : label)) },
  );
}

export function sankey(input: Omit<DistributionInput, "dimension">, middle: SankeyMiddle): Sankey {
  const paths = [0, 1, 2].reduce(folded, pathsOf(input, middle));
  const total = paths.reduce((sum, p) => sum + toChartNumber(p.amount), 0);
  if (total === 0) return { levels: [], links: [] };
  // A mesma escala nos três níveis: a do que tem mais partes (e mais espaços entre elas).
  const most = Math.max(...[0, 1, 2].map((i) => new Set(paths.map((p) => p.labels[i])).size));
  const scale = (100 - GAP * (most - 1)) / total;

  // O nível seguinte segue a ordem do anterior: menos faixas cruzadas.
  let order = new Map<string, number>();
  const levels = [0, 1, 2].map((level) => {
    const groups = new Map<string, Path[]>();
    for (const p of paths) groups.set(p.labels[level], [...(groups.get(p.labels[level]) ?? []), p]);
    const before = order;
    const placeOf = (group: Path[]) => {
      const size = group.reduce((sum, p) => sum + toChartNumber(p.amount), 0);
      return level === 0
        ? -size
        : group.reduce(
            (sum, p) =>
              sum + (before.get(p.labels[level - 1]) ?? 0) * (toChartNumber(p.amount) / size),
            0,
          );
    };
    let top = 0;
    const nodes = [...groups.entries()]
      .map(([label, group]) => ({ label, group, place: placeOf(group) }))
      .sort((a, b) => a.place - b.place || a.label.localeCompare(b.label, "pt-BR"))
      .map(({ label, group }): SankeyNode => {
        const amount = sumMoney(group.map((p) => p.amount));
        const height = toChartNumber(amount) * scale;
        const node = {
          key: label,
          label,
          amount,
          top,
          height,
          item: new Set(group.map((p) => classKey(p.item))).size === 1 ? group[0].item : null,
        };
        top += height + GAP;
        return node;
      });
    order = new Map(nodes.map((n) => [n.label, n.top + n.height / 2]));
    return nodes;
  });

  const links = [0, 1].map((level) => {
    const used = { from: new Map<string, number>(), to: new Map<string, number>() };
    const flows = new Map<string, { from: string; to: string; size: number; item: Classed }>();
    for (const p of paths) {
      const [from, to] = [p.labels[level], p.labels[level + 1]];
      const key = JSON.stringify([from, to, classKey(p.item)]);
      const flow = flows.get(key) ?? { from, to, size: 0, item: p.item };
      flow.size += toChartNumber(p.amount) * scale;
      flows.set(key, flow);
    }
    const at = (nodes: SankeyNode[], label: string) => nodes.find((n) => n.label === label)!.top;
    const place = (side: "from" | "to", nodes: SankeyNode[], label: string, size: number) => {
      const top = at(nodes, label) + (used[side].get(label) ?? 0);
      used[side].set(label, (used[side].get(label) ?? 0) + size);
      return { top, bottom: top + size };
    };
    return [...flows.entries()]
      .sort(
        ([, a], [, b]) =>
          at(levels[level], a.from) - at(levels[level], b.from) ||
          at(levels[level + 1], a.to) - at(levels[level + 1], b.to),
      )
      .map(([key, flow]) => ({
        key,
        item: flow.item,
        from: place("from", levels[level], flow.from, flow.size),
        to: place("to", levels[level + 1], flow.to, flow.size),
      }));
  });
  return { levels, links };
}

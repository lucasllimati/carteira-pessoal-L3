/** O caminho do dinheiro no mês: de onde veio, para onde foi e o que sobrou, em centavos. */
import { fromCents, sumMoney, toCents } from "./decimal";
import { type CategoryBar } from "./finance";

export type PathNode = {
  key: string;
  label: string;
  total: string;
  /** Categoria (ou `none`) que abre os lançamentos; sem isto, o nó não abre nada. */
  category?: string;
  kind: "income" | "expense" | "left";
};
export type MoneyPath = { from: PathNode[]; to: PathNode[]; total: string };

const ZERO = BigInt(0);
const MAX_FROM = 4;
const MAX_TO = 7;

/** Os maiores ficam; o resto vira uma linha só. */
function top(bars: CategoryBar[], kind: "income" | "expense", max: number): PathNode[] {
  const rows = bars
    .filter((bar) => toCents(bar.total) > ZERO)
    .sort((a, b) => (toCents(a.total) < toCents(b.total) ? 1 : -1))
    .map((bar) => ({
      key: bar.key,
      label: bar.label,
      total: bar.total,
      category: bar.key,
      kind,
    }));
  if (rows.length <= max) return rows;
  const rest = rows.slice(max - 1);
  return [
    ...rows.slice(0, max - 1),
    {
      key: "rest",
      label: `Outras ${rest.length}`,
      total: sumMoney(rest.map((row) => row.total)),
      kind,
    },
  ];
}

/** O que foi para a caixinha (ou investimentos) e o que voltou, por categoria fora dos totais. */
export type MovedBar = { key: string; label: string; stored: string; taken: string };

function movedNodes(moved: MovedBar[], side: "stored" | "taken"): PathNode[] {
  return moved
    .filter((bar) => toCents(bar[side]) > ZERO)
    .map((bar) => ({
      key: bar.key,
      label: bar.label,
      total: bar[side],
      category: bar.key,
      kind: "left" as const,
    }));
}

/**
 * Os dois lados somam o mesmo: o que faltou veio do que a pessoa já tinha; o que sobrou, fica.
 * O dinheiro da caixinha entra dos dois lados sem virar renda nem gasto: com ele, o resto é o
 * que ficou na conta, e não o "Sobrou" do mês.
 */
export function moneyPath(
  income: CategoryBar[],
  expense: CategoryBar[],
  moved: MovedBar[] = [],
): MoneyPath | null {
  const taken = movedNodes(moved, "taken");
  const stored = movedNodes(moved, "stored");
  const from = [...top(income, "income", MAX_FROM), ...taken];
  const to = [...top(expense, "expense", MAX_TO), ...stored];
  const came = toCents(sumMoney(from.map((n) => n.total)));
  const went = toCents(sumMoney(to.map((n) => n.total)));
  if (came === ZERO || went === ZERO) return null;
  if (came < went)
    from.push({
      key: "before",
      label: "Do que você já tinha",
      total: fromCents(went - came),
      kind: "left",
    });
  if (came > went)
    to.push({
      key: "left",
      label: taken.length + stored.length > 0 ? "Ficou na conta" : "Sobrou",
      total: fromCents(came - went),
      kind: "left",
    });
  return { from, to, total: fromCents(came > went ? came : went) };
}

export type Band = { top: number; size: number; center: number; joint: number };
/** Altura que cabe o nome e o valor de um nó. */
const SLOT = 40;
const FLOW = 200;

/** Onde cada nó e a faixa dele ficam (px): a faixa segue o valor, e o texto nunca se encosta. */
export function pathLayout(path: MoneyPath): { height: number; from: Band[]; to: Band[] } {
  const whole = Number(toCents(path.total));
  const size = (node: PathNode) => Math.max(2, (Number(toCents(node.total)) / whole) * FLOW);
  const slot = (node: PathNode) => Math.max(SLOT, size(node) + 6);
  const tall = (nodes: PathNode[]) => nodes.reduce((sum, node) => sum + slot(node), 0);
  const height = Math.max(tall(path.from), tall(path.to), FLOW);
  const place = (nodes: PathNode[]): Band[] => {
    let y = (height - tall(nodes)) / 2;
    let joint = (height - FLOW) / 2;
    return nodes.map((node) => {
      const center = y + slot(node) / 2;
      const band = { size: size(node), center, top: center - size(node) / 2, joint };
      y += slot(node);
      joint += (Number(toCents(node.total)) / whole) * FLOW;
      return band;
    });
  };
  return { height, from: place(path.from), to: place(path.to) };
}

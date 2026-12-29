"use client";

import { Fragment, useState } from "react";

import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { percentOf } from "@/lib/decimal";
import { formatMoney } from "@/lib/format";
import type { PathNode } from "@/lib/money-path";
import {
  type Choice,
  choose,
  type Column,
  type Level,
  moneyTree,
  NO_CHOICE,
  type Ribbon,
  type TreeData,
  treeLayout,
} from "@/lib/money-tree";

import type { OpenEntries } from "./finance-view";

const COLOR: Record<PathNode["kind"], string> = {
  income: "var(--series-1)",
  expense: "var(--series-2)",
  left: "var(--series-1)",
};
const HEAD: Record<Level, string> = {
  from: "De onde veio",
  to: "Para onde foi",
  sub: "Subcategoria",
  entry: "Lançamentos",
};
const WIDTH = 100;
const BAR = 3;

/** Uma faixa de um nó ao outro; ao abrir um nó, ela se alarga até a coluna nova. */
function shape({ start, startSize, end, endSize }: Ribbon): string {
  const [x1, x2, mid] = [BAR, WIDTH - BAR, WIDTH / 2];
  return `M${x1},${start}C${mid},${start} ${mid},${end} ${x2},${end}V${end + endSize}C${mid},${end + endSize} ${mid},${start + startSize} ${x1},${start + startSize}Z`;
}

/**
 * O caminho do dinheiro que se abre a cada toque (skill dataviz): a faixa liga um nó ao outro e a
 * grossura é o valor, com o nome, o valor e a parte escritos ao lado. Verde é o que entrou ou
 * ficou; âmbar, o que saiu. No celular aparecem as duas últimas colunas, e o rastro volta.
 * Oculto, só os nomes: a grossura contaria o valor.
 */
export function MoneyPathCard({
  data,
  hidden,
  onEntries,
  start = NO_CHOICE,
  refunds = null,
  children,
}: {
  data: TreeData;
  hidden: boolean;
  onEntries: OpenEntries;
  /** O que já vem aberto. */
  start?: Choice;
  /** Quanto dos gastos alguém devolveu; nulo, nada. */
  refunds?: string | null;
  /** O mesmo, por escrito. */
  children?: React.ReactNode;
}) {
  const [choice, setChoice] = useState(start);
  const [over, setOver] = useState<string | null>(null);
  const tree = moneyTree(data, choice);
  const { height, bands, ribbons } = treeLayout(tree);
  const count = tree.columns.length;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const update = (next: Choice) => {
    setOver(null);
    setChoice(next);
  };
  const trail = tree.columns.flatMap((column) => {
    const node = column.nodes.find((n) => n.key === column.chosen);
    return node && column.level !== "entry" ? [{ level: column.level, node }] : [];
  });
  const last = trail.at(-1);

  const press = (column: Column, node: PathNode) => {
    if (node.key === "rest") return update({ ...choice, wide: [...choice.wide, column.level] });
    if (column.level !== "entry") return update(choose(choice, column.level, node.key));
    const entry = data.transactions.find((t) => t.id === node.key);
    if (entry) onEntries({ q: node.label, month: entry.posted_on.slice(0, 7) });
  };

  return (
    <section aria-labelledby="caminho" className={CARD}>
      <div>
        <h2 id="caminho" className={CARD_TITLE}>
          O caminho do dinheiro
        </h2>
        <p className={SUBTITLE}>
          Toque num nome para abrir o que tem dentro; toque de novo para fechar.
        </p>
        {refunds !== null && (
          <p className={SUBTITLE}>
            <strong className="font-semibold">Reembolsos:</strong> {money(refunds)} destes gastos
            voltaram para você. Aqui o gasto aparece inteiro; no total do mês conta só a sua parte.
          </p>
        )}
      </div>
      <div className="flex min-h-9 flex-wrap items-center gap-x-2 gap-y-1 text-sm">
        <nav aria-label="O que está aberto" className="min-w-0 flex-1 basis-56">
          <ol className="flex flex-wrap items-center gap-x-2">
            <li>
              {trail.length === 0 ? (
                <span className="font-semibold">Tudo do mês</span>
              ) : (
                <button type="button" onClick={() => update(NO_CHOICE)} className={BTN_LINK}>
                  Tudo do mês
                </button>
              )}
            </li>
            {trail.map(({ level, node }, index) => (
              <li key={level} className="flex min-w-0 items-center gap-2">
                <span aria-hidden="true" className="text-muted">
                  ›
                </span>
                {index === trail.length - 1 ? (
                  <span aria-live="polite" className="font-semibold break-words">
                    {node.label}
                  </span>
                ) : (
                  <button
                    type="button"
                    onClick={() => {
                      // Fechar o nível seguinte é tocar nele de novo.
                      const next = trail[index + 1];
                      update(choose(choice, next.level as "to" | "sub", next.node.key));
                    }}
                    className={BTN_LINK}
                  >
                    {node.label}
                  </button>
                )}
              </li>
            ))}
          </ol>
        </nav>
        {last && filterOf(trail) && (
          <button
            type="button"
            onClick={() => onEntries(filterOf(trail) ?? {})}
            className={BTN_LINK}
          >
            Ver lançamentos
          </button>
        )}
      </div>
      <div className="flex gap-2 text-xs sm:gap-3 sm:text-sm">
        {tree.columns.map((column, i) => (
          <Fragment key={column.level}>
            <div
              className={`min-w-0 ${i < count - 2 ? "hidden lg:block" : ""} ${
                hidden
                  ? "flex-1"
                  : `w-[6.75rem] shrink-0 sm:w-44 ${count > 2 ? "lg:w-40" : "lg:w-56"}`
              }`}
            >
              <h3 className={`text-muted mb-2 h-5 truncate text-xs ${i === 0 ? "text-right" : ""}`}>
                {HEAD[column.level]}
              </h3>
              <ul
                aria-label={HEAD[column.level]}
                className={hidden ? "flex flex-col gap-2" : "relative"}
                style={hidden ? undefined : { height }}
              >
                {column.nodes.map((node, index) => (
                  <li
                    key={node.key}
                    className={
                      hidden
                        ? ""
                        : `absolute inset-x-0 -translate-y-1/2 ${i === 0 ? "text-right" : ""}`
                    }
                    style={hidden ? undefined : { top: bands[i][index].center }}
                  >
                    <Label
                      node={node}
                      column={column}
                      hidden={hidden}
                      opens={opens(column.level, node)}
                      onPress={() => press(column, node)}
                    />
                  </li>
                ))}
              </ul>
            </div>
            {!hidden && i < count - 1 && (
              <svg
                aria-hidden="true"
                viewBox={`0 0 ${WIDTH} ${height}`}
                preserveAspectRatio="none"
                className={`mt-7 min-w-0 flex-1 ${i < count - 2 ? "hidden lg:block" : ""}`}
                style={{ height }}
              >
                {ribbons[i].map((ribbon) => {
                  const from = column.nodes[ribbon.from];
                  const to = tree.columns[i + 1].nodes[ribbon.to];
                  const key = `${i}-${from.key}-${to.key}`;
                  return (
                    <path
                      key={key}
                      d={shape(ribbon)}
                      fill={COLOR[to.kind]}
                      opacity={over === key ? 0.6 : ribbon.on ? 0.3 : 0.08}
                      className="transition-opacity"
                      onMouseEnter={() => setOver(key)}
                      onMouseLeave={() => setOver(null)}
                    >
                      <title>{`${from.label} → ${to.label}: ${money(ribbon.total)}`}</title>
                    </path>
                  );
                })}
                {([i, i + 1] as const).map((at) =>
                  tree.columns[at].nodes.map((node, index) => (
                    <rect
                      key={`${at}-${node.key}`}
                      fill={COLOR[node.kind]}
                      opacity={dim(tree.columns[at], node) ? 0.3 : 1}
                      x={at === i ? 0 : WIDTH - BAR}
                      y={bands[at][index].top}
                      width={BAR}
                      height={bands[at][index].size}
                    />
                  )),
                )}
              </svg>
            )}
          </Fragment>
        ))}
      </div>
      {children && (
        <details className="text-sm">
          <summary className="text-brand focus-visible:outline-brand flex min-h-11 cursor-pointer items-center font-medium focus-visible:outline-2">
            O que cada entrada pagou, em lista
          </summary>
          {children}
        </details>
      )}
    </section>
  );
}

const dim = (column: Column, node: PathNode) =>
  column.chosen !== undefined && column.chosen !== node.key;

/** O que sobrou na conta não tem o que abrir; um lançamento apagado também não. */
const opens = (level: Level, node: PathNode) =>
  node.key === "rest" || (node.key !== "left" && node.key !== "gone") || level === "from";

/** Os filtros de Lançamentos para o que está aberto; o que já tinha não é uma categoria. */
function filterOf(trail: { level: Level; node: PathNode }[]) {
  const at = (level: Level) => trail.find((step) => step.level === level)?.node;
  const node = at("to") ?? at("from");
  if (node?.category === undefined) return null;
  const sub = at("sub")?.category;
  const way = node.kind === "income" ? ("in" as const) : ("out" as const);
  return {
    category: node.category,
    way: node.category === "none" ? way : undefined,
    subcategory: sub === "none" ? undefined : sub,
  };
}

function Label({
  node,
  column,
  hidden,
  opens: canOpen,
  onPress,
}: {
  node: PathNode;
  column: Column;
  hidden: boolean;
  opens: boolean;
  onPress: () => void;
}) {
  const chosen = column.chosen === node.key;
  const share = percentOf(node.total, column.total, 0);
  const text = (
    <>
      <span className={`block truncate ${chosen ? "font-bold" : "font-medium"}`} title={node.label}>
        {node.label}
      </span>
      <span className="text-muted block tabular-nums">
        {formatMoney(node.total, "BRL", hidden)}
        {!hidden && share !== null && <span className="hidden sm:inline"> · {share}%</span>}
      </span>
    </>
  );
  if (!canOpen) return <div className="px-1 leading-tight">{text}</div>;
  const isStep = column.level !== "entry" && node.key !== "rest";
  return (
    <button
      type="button"
      aria-expanded={isStep ? chosen : undefined}
      onClick={onPress}
      className={`focus-visible:outline-brand hover:bg-mist block w-full rounded-lg px-1 py-0.5 [text-align:inherit] text-[length:inherit] leading-tight focus-visible:outline-2 ${chosen ? "bg-mist" : ""}`}
    >
      {text}
      {column.level === "entry" && node.key !== "rest" && (
        <span className="sr-only"> Ver o lançamento</span>
      )}
    </button>
  );
}

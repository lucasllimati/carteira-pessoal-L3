"use client";

import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { formatMoney } from "@/lib/format";
import {
  type Band,
  type MoneyPath,
  type PathNode,
  pathLayout,
  type Ribbon,
} from "@/lib/money-path";

import type { OpenEntries } from "./finance-view";

const COLOR: Record<PathNode["kind"], string> = {
  income: "var(--series-1)",
  expense: "var(--series-2)",
  left: "var(--series-1)",
};
const WIDTH = 100;
const BAR = 3;

/** Uma faixa da entrada até o que ela pagou, com a mesma grossura do começo ao fim. */
function shape({ start, end, size }: Ribbon): string {
  const [x1, x2, mid] = [BAR, WIDTH - BAR, WIDTH / 2];
  return `M${x1},${start}C${mid},${start} ${mid},${end} ${x2},${end}V${end + size}C${mid},${end + size} ${mid},${start + size} ${x1},${start + size}Z`;
}

/**
 * O que cada entrada pagou (skill dataviz): a faixa liga uma à outra e a grossura é o valor, com
 * o nome e o valor escritos ao lado. Verde é o que entrou ou ficou; âmbar, o que saiu. A lista
 * logo abaixo diz o mesmo em texto.
 * Oculto, só os nomes: a grossura contaria o valor.
 */
export function MoneyPathCard({
  path,
  hidden,
  onEntries,
  children,
}: {
  path: MoneyPath;
  hidden: boolean;
  onEntries: OpenEntries;
  /** O mesmo, por escrito. */
  children?: React.ReactNode;
}) {
  const layout = pathLayout(path);
  const column = (nodes: PathNode[], bands: Band[], side: "from" | "to") => (
    <ul
      aria-label={side === "from" ? "De onde veio" : "Para onde foi"}
      className={
        hidden
          ? "flex min-w-0 flex-1 flex-col gap-2"
          : "relative w-[6.5rem] shrink-0 sm:w-44 lg:w-56"
      }
    >
      {nodes.map((node, index) => (
        <li
          key={node.key}
          className={
            hidden
              ? ""
              : `absolute inset-x-0 -translate-y-1/2 ${side === "from" ? "text-right" : ""}`
          }
          style={hidden ? undefined : { top: bands[index].center }}
        >
          <Label node={node} hidden={hidden} onEntries={onEntries} />
        </li>
      ))}
    </ul>
  );
  return (
    <section aria-labelledby="caminho" className={CARD}>
      <div>
        <h2 id="caminho" className={CARD_TITLE}>
          O caminho do dinheiro
        </h2>
        <p className={SUBTITLE}>
          O que cada entrada pagou, em reais, com o que você guardou e tirou da caixinha. Toque num
          nome para ver os lançamentos.
        </p>
      </div>
      <div
        className="flex gap-2 text-xs sm:gap-3 sm:text-sm"
        style={hidden ? undefined : { height: layout.height }}
      >
        {column(path.from, layout.from, "from")}
        {!hidden && (
          <svg
            aria-hidden="true"
            viewBox={`0 0 ${WIDTH} ${layout.height}`}
            preserveAspectRatio="none"
            className="h-full min-w-0 flex-1"
          >
            {layout.ribbons.map((ribbon) => (
              <path
                key={`${ribbon.from}-${ribbon.to}`}
                d={shape(ribbon)}
                fill={COLOR[path.to[ribbon.to].kind]}
                opacity={0.3}
              />
            ))}
            {(["from", "to"] as const).map((side) =>
              path[side].map((node, index) => (
                <rect
                  key={`${side}-${node.key}`}
                  fill={COLOR[node.kind]}
                  x={side === "from" ? 0 : WIDTH - BAR}
                  y={layout[side][index].top}
                  width={BAR}
                  height={layout[side][index].size}
                />
              )),
            )}
          </svg>
        )}
        {column(path.to, layout.to, "to")}
      </div>
      {children}
    </section>
  );
}

function Label({
  node,
  hidden,
  onEntries,
}: {
  node: PathNode;
  hidden: boolean;
  onEntries: OpenEntries;
}) {
  const text = (
    <>
      <span className="block truncate font-medium" title={node.label}>
        {node.label}
      </span>
      <span className="text-muted block tabular-nums">
        {formatMoney(node.total, "BRL", hidden)}
      </span>
    </>
  );
  const { category } = node;
  if (category === undefined) return <div className="leading-tight">{text}</div>;
  return (
    <button
      type="button"
      onClick={() =>
        onEntries({
          category,
          way:
            category === "none" && node.kind === "income"
              ? "in"
              : category === "none"
                ? "out"
                : undefined,
        })
      }
      className="focus-visible:outline-brand block w-full rounded [text-align:inherit] text-[length:inherit] leading-tight hover:underline focus-visible:outline-2"
    >
      {text}
      <span className="sr-only"> Ver os lançamentos</span>
    </button>
  );
}

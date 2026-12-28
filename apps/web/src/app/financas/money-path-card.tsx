"use client";

import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { formatMoney } from "@/lib/format";
import { type Band, type MoneyPath, type PathNode, pathLayout } from "@/lib/money-path";

import type { OpenEntries } from "./finance-view";

const COLOR: Record<PathNode["kind"], string> = {
  income: "var(--series-1)",
  expense: "var(--series-2)",
  left: "var(--series-1)",
};
const WIDTH = 100;
const BAR = 3;

/** Uma faixa que sai do nó e chega ao meio (ou o contrário), com a mesma grossura. */
function ribbon(band: Band, side: "from" | "to"): string {
  const [x1, x2, start, end] =
    side === "from"
      ? [BAR, WIDTH / 2, band.top, band.joint]
      : [WIDTH / 2, WIDTH - BAR, band.joint, band.top];
  const mid = (x1 + x2) / 2;
  const { size } = band;
  return `M${x1},${start}C${mid},${start} ${mid},${end} ${x2},${end}V${end + size}C${mid},${end + size} ${mid},${start + size} ${x1},${start + size}Z`;
}

/**
 * De onde veio e para onde foi o dinheiro do mês (skill dataviz): a grossura da faixa é o valor,
 * com o nome e o valor escritos ao lado. Verde é o que entrou ou ficou; âmbar, o que saiu.
 * Oculto, só os nomes: a grossura contaria o valor.
 */
export function MoneyPathCard({
  path,
  hidden,
  onEntries,
}: {
  path: MoneyPath;
  hidden: boolean;
  onEntries: OpenEntries;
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
          De onde veio e para onde foi, em reais, com o que você guardou e tirou da caixinha. Toque
          num nome para ver os lançamentos.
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
            {(["from", "to"] as const).map((side) =>
              path[side].map((node, index) => {
                const band = layout[side][index];
                return (
                  <g key={`${side}-${node.key}`} fill={COLOR[node.kind]}>
                    <path d={ribbon(band, side)} opacity={0.3} />
                    <rect
                      x={side === "from" ? 0 : WIDTH - BAR}
                      y={band.top}
                      width={BAR}
                      height={band.size}
                    />
                  </g>
                );
              }),
            )}
          </svg>
        )}
        {column(path.to, layout.to, "to")}
      </div>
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

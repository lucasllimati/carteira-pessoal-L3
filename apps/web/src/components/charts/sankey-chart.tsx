"use client";

import { useState } from "react";

import { ChartHead } from "./chart-help";
import type { Sankey, SankeyNode } from "@/lib/sankey";
import type { Classed } from "@/lib/class-key";

/** Abaixo desta altura (em % do desenho) o nome não cabe ao lado do bloco. */
const LABEL_FROM = 3.5;

/**
 * Diagrama de fluxo (Sankey) em três níveis: cada faixa liga uma parte à seguinte, da grossura do
 * que vale. A cor é a do tipo do começo ao fim. O toque num bloco destaca e escreve o valor;
 * quem usa leitor de tela ouve cada bloco com o valor.
 */
export function SankeyChart({
  data,
  names,
  textOf,
  colorOf,
  ariaLabel,
}: {
  data: Sankey;
  names: string[];
  textOf: (node: SankeyNode) => string;
  colorOf: (item: Classed | null) => string;
  ariaLabel: string;
}) {
  const [active, setActive] = useState<string | null>(null);
  const place = (level: number) => (level === 0 ? 0 : level === 1 ? 36 : 72);
  const nodeAt = data.levels.flatMap((nodes, level) =>
    nodes.map((node) => ({ node, level, id: `${level}-${node.key}` })),
  );
  const current = nodeAt.find((n) => n.id === active);
  return (
    <figure aria-label={ariaLabel} className="flex flex-col gap-3">
      <ChartHead
        lines={[
          "Da esquerda para a direita, o mesmo dinheiro dividido de três jeitos.",
          "Faixa mais grossa é valor maior; a cor é o tipo.",
          "Toque num bloco para ver o valor. Os pequenos demais para o nome aparecem ao tocar.",
        ]}
      >
        <p role="status" className="min-h-5 text-sm">
          {current ? (
            <>
              <strong>{current.node.label}</strong>: {textOf(current.node)}
            </>
          ) : (
            <span className="text-muted">Toque num bloco para ver quanto vale.</span>
          )}
        </p>
      </ChartHead>
      <div aria-hidden="true" className="text-muted relative h-4 text-xs font-medium">
        {names.map((name, level) => (
          <span key={name} className="absolute" style={{ left: `${place(level)}%` }}>
            {name}
          </span>
        ))}
      </div>
      <div className="relative h-[28rem]">
        <svg
          aria-hidden="true"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          className="absolute inset-0 size-full"
        >
          {data.links.flatMap((links, level) => {
            const [x1, x2] = [place(level) + 2, place(level + 1)];
            const mid = (x1 + x2) / 2;
            return links.map(({ key, from, to, item }) => (
              <path
                key={`${level}-${key}`}
                d={`M ${x1} ${from.top} C ${mid} ${from.top} ${mid} ${to.top} ${x2} ${to.top} L ${x2} ${to.bottom} C ${mid} ${to.bottom} ${mid} ${from.bottom} ${x1} ${from.bottom} Z`}
                fill={colorOf(item)}
                fillOpacity={0.28}
              />
            ));
          })}
        </svg>
        {nodeAt.map(({ node, level, id }) => (
          <button
            key={id}
            type="button"
            aria-label={`${names[level]} ${node.label}: ${textOf(node)}`}
            onMouseEnter={() => setActive(id)}
            onMouseLeave={() => setActive(null)}
            onFocus={() => setActive(id)}
            onBlur={() => setActive(null)}
            onClick={() => setActive(id)}
            className="focus-visible:outline-brand absolute flex items-center gap-1.5 text-left focus-visible:outline-2"
            style={{
              left: `${place(level)}%`,
              top: `${node.top}%`,
              height: `max(3px, ${node.height}%)`,
              width: level === 2 ? "28%" : "26%",
            }}
          >
            <span
              className="h-full w-[7.5%] shrink-0 rounded-[2px] forced-color-adjust-none"
              style={{ background: colorOf(node.item) }}
            />
            {(node.height >= LABEL_FROM || active === id) && (
              <span className="text-ink bg-surface/70 min-w-0 truncate rounded px-0.5 text-xs font-medium">
                {node.label}
              </span>
            )}
          </button>
        ))}
      </div>
    </figure>
  );
}

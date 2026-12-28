"use client";

import { ChartHelp, DONUT_HELP } from "./chart-help";

/**
 * Rosca da distribuição (pedido explícito do dono; plano 2026-11-28-asset-distribution).
 * A skill dataviz prefere barras para comparar partes, por isso a rosca vem sempre ao
 * lado de uma lista ordenada com nome, valor e % (é onde se compara com precisão, e é a
 * alternativa em texto). Até 7 partes em cores categóricas fixas (`--cat-1..7`), "Outros"
 * em cinza (`--cat-other`), 2px de espaço entre as fatias. O centro mostra a parte em
 * destaque (hover ou foco, na rosca ou na lista) ou o total.
 */

export type DonutSlice = {
  key: string;
  label: string;
  /** 0–100, uma casa. */
  percent: number;
  /** Valor já formatado (ou oculto) para o centro. */
  text: string;
  color: string;
};

const SIZE = 200;
const RADIUS = 78;
const WIDTH = 30;
const GAP_DEGREES = 1.2; // ~2px no raio externo

function point(angle: number, radius: number): [number, number] {
  const radians = ((angle - 90) * Math.PI) / 180;
  return [SIZE / 2 + radius * Math.cos(radians), SIZE / 2 + radius * Math.sin(radians)];
}

function arc(start: number, end: number): string {
  const [x1, y1] = point(start, RADIUS);
  const [x2, y2] = point(end, RADIUS);
  const large = end - start > 180 ? 1 : 0;
  return `M ${x1} ${y1} A ${RADIUS} ${RADIUS} 0 ${large} 1 ${x2} ${y2}`;
}

export function sliceColor(index: number, other: boolean): string {
  return other ? "var(--cat-other)" : `var(--cat-${(index % 7) + 1})`;
}

export function DonutChart({
  slices,
  totalLabel,
  totalText,
  active,
  onActive,
  onChoose,
  ariaLabel,
}: {
  slices: DonutSlice[];
  totalLabel: string;
  totalText: string;
  active: string | null;
  onActive: (key: string | null) => void;
  /** Toque na fatia; quem usa o teclado faz o mesmo pela lista ao lado. */
  onChoose?: (key: string) => void;
  ariaLabel: string;
}) {
  const sum = slices.reduce((total, slice) => total + slice.percent, 0) || 1;
  let angle = 0;
  const shown = slices.find((slice) => slice.key === active);
  const single = slices.length === 1;
  return (
    <div className="relative mx-auto w-full max-w-[16rem]">
      <span className="absolute top-0 right-0">
        <ChartHelp lines={DONUT_HELP} />
      </span>
      <svg viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label={ariaLabel} className="w-full">
        <circle
          cx={SIZE / 2}
          cy={SIZE / 2}
          r={RADIUS}
          fill="none"
          stroke="var(--mist)"
          strokeWidth={WIDTH}
        />
        {single ? (
          <circle
            cx={SIZE / 2}
            cy={SIZE / 2}
            r={RADIUS}
            fill="none"
            stroke={slices[0].color}
            strokeWidth={WIDTH}
            onClick={onChoose && (() => onChoose(slices[0].key))}
            className={onChoose && "cursor-pointer"}
            onMouseEnter={() => onActive(slices[0].key)}
            onMouseLeave={() => onActive(null)}
          />
        ) : (
          slices.map((slice) => {
            const sweep = (slice.percent / sum) * 360;
            const start = angle + GAP_DEGREES / 2;
            const end = angle + Math.max(sweep - GAP_DEGREES / 2, start - angle + 0.01);
            angle += sweep;
            if (sweep < GAP_DEGREES) return null;
            const dimmed = active !== null && active !== slice.key;
            return (
              <path
                key={slice.key}
                d={arc(start, end)}
                fill="none"
                stroke={slice.color}
                strokeWidth={active === slice.key ? WIDTH + 6 : WIDTH}
                opacity={dimmed ? 0.35 : 1}
                onClick={onChoose && (() => onChoose(slice.key))}
                className={onChoose && "cursor-pointer"}
                onMouseEnter={() => onActive(slice.key)}
                onMouseLeave={() => onActive(null)}
              >
                <title>{`${slice.label}: ${slice.percent.toLocaleString("pt-BR")}%`}</title>
              </path>
            );
          })
        )}
        <text
          x={SIZE / 2}
          y={SIZE / 2 - 6}
          textAnchor="middle"
          className="fill-muted text-xs"
          aria-hidden="true"
        >
          {shown ? shown.label.slice(0, 22) : totalLabel}
        </text>
        <text
          x={SIZE / 2}
          y={SIZE / 2 + 14}
          textAnchor="middle"
          className="fill-ink text-[15px] font-semibold"
          aria-hidden="true"
        >
          {shown ? `${shown.percent.toLocaleString("pt-BR")}%` : totalText}
        </text>
      </svg>
    </div>
  );
}

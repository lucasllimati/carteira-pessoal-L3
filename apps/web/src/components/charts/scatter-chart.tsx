"use client";

import { useState } from "react";

import { ChartHead } from "./chart-help";
import { CHART_FIGURE, ChartTip, ChartTipStrip, type TipRow } from "./chart-tip";

export type ScatterPoint = {
  key: string;
  label: string;
  x: number;
  y: number;
  /** Tamanho da bolinha (a área acompanha o valor). */
  size: number;
  color: string;
  rows: TipRow[];
};

const MIN = 12;
const MAX = 44;
/** Nomes escritos ao lado: só os maiores, para não embolar; os outros estão na dica e na tabela. */
const LABELS = 6;

/** O passo "redondo" que divide o eixo em cerca de quatro partes. */
function stepOf(range: number): number {
  const rough = range / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  return ([1, 2, 5, 10].find((n) => n * power >= rough) ?? 10) * power;
}

function axisOf(values: number[], fromZero: boolean) {
  const low = fromZero ? 0 : Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const step = stepOf(high - low || 1);
  const start = Math.floor(low / step) * step;
  const end = Math.ceil((high + step * 0.25) / step) * step;
  const ticks = Array.from({ length: Math.round((end - start) / step) + 1 }, (_, i) =>
    Number((start + i * step).toFixed(6)),
  );
  return { start, end, ticks };
}

/**
 * Dispersão com bolinhas (skill dataviz): cada ponto é um ativo, com 2px da cor do fundo em volta
 * para as que se cruzam. O leitor de tela lê a tabela ao lado, que é de quem chama.
 */
export function ScatterChart({
  points,
  reference,
  xName,
  yName,
  formatTick,
  help,
  ariaLabel,
}: {
  points: ScatterPoint[];
  /** Linha vertical com nome (ex.: a oscilação do Ibovespa). */
  reference?: { x: number; label: string } | null;
  xName: string;
  yName: string;
  formatTick: (value: number) => string;
  help: string[];
  ariaLabel: string;
}) {
  const [active, setActive] = useState<string | null>(null);
  if (points.length === 0) return null;
  const x = axisOf([...points.map((p) => p.x), ...(reference ? [reference.x] : [])], true);
  const y = axisOf(
    points.map((p) => p.y),
    false,
  );
  const left = (value: number) => ((value - x.start) / (x.end - x.start)) * 100;
  const top = (value: number) => ((y.end - value) / (y.end - y.start)) * 100;
  const largest = Math.max(...points.map((p) => p.size), 1);
  // As menores por cima das maiores: nenhuma fica escondida.
  const drawn = [...points].sort((a, b) => b.size - a.size);
  const named = new Set(drawn.slice(0, LABELS).map((p) => p.key));
  const current = points.find((p) => p.key === active);
  const tip = (point: ScatterPoint) => ({ title: point.label, rows: point.rows });
  return (
    <figure aria-label={ariaLabel} className={CHART_FIGURE}>
      <ChartHead lines={help}>
        <p className="text-muted text-xs">{yName} ↑</p>
      </ChartHead>
      <div className="relative ml-12 h-72">
        <div aria-hidden="true" className="absolute inset-0">
          {y.ticks.map((tick) => (
            <div key={tick} className="absolute inset-x-0" style={{ top: `${top(tick)}%` }}>
              <div
                className={`border-t ${tick === 0 ? "border-muted/50" : "border-line border-dashed"}`}
              />
              <span className="text-muted absolute right-full -translate-y-1/2 pr-2 text-xs whitespace-nowrap tabular-nums">
                {formatTick(tick)}
              </span>
            </div>
          ))}
          {reference && (
            <div
              className="border-ink/60 absolute inset-y-0 border-l border-dashed"
              style={{ left: `${left(reference.x)}%` }}
            >
              <span
                className={`bg-surface text-muted absolute top-0 px-1 text-xs whitespace-nowrap ${left(reference.x) > 60 ? "right-1" : "left-1"}`}
              >
                {reference.label}
              </span>
            </div>
          )}
        </div>
        {drawn.map((point) => {
          const width = MIN + (MAX - MIN) * Math.sqrt(Math.max(0, point.size) / largest);
          const at = left(point.x);
          return (
            <button
              key={point.key}
              type="button"
              aria-label={`${point.label}: ${point.rows.map((r) => `${r.name} ${r.value}`).join(", ")}`}
              onFocus={() => setActive(point.key)}
              onBlur={() => setActive(null)}
              onClick={() => setActive(point.key)}
              onMouseEnter={() => setActive(point.key)}
              onMouseLeave={() => setActive(null)}
              className="focus-visible:outline-brand absolute flex size-11 -translate-x-1/2 -translate-y-1/2 items-center justify-center rounded-full focus-visible:outline-2"
              style={{ left: `${at}%`, top: `${top(point.y)}%` }}
            >
              <span
                className={`border-surface block shrink-0 rounded-full border-2 forced-color-adjust-none ${active === null || active === point.key ? "" : "opacity-40"}`}
                style={{ width, height: width, background: point.color }}
              />
              {(active === null ? named.has(point.key) : active === point.key) && (
                <span
                  aria-hidden="true"
                  className="text-ink pointer-events-none absolute text-xs font-medium whitespace-nowrap"
                  style={{ [at > 75 ? "right" : "left"]: `calc(50% + ${width / 2 + 2}px)` }}
                >
                  {point.label}
                </span>
              )}
            </button>
          );
        })}
        {current && (
          <div className="pointer-events-none absolute inset-0">
            <ChartTip tip={tip(current)} x={left(current.x)} gap={4} />
          </div>
        )}
      </div>
      <div aria-hidden="true" className="text-muted relative ml-12 h-9 text-xs tabular-nums">
        {x.ticks.map((tick) => (
          <span
            key={tick}
            className="absolute top-0 -translate-x-1/2 last-of-type:-translate-x-full"
            style={{ left: `${left(tick)}%` }}
          >
            {formatTick(tick)}
          </span>
        ))}
        <p className="absolute right-0 bottom-0">{xName} →</p>
      </div>
      <ChartTipStrip tip={tip(current ?? drawn[0])} />
    </figure>
  );
}

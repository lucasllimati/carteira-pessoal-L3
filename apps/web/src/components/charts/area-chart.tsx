"use client";

import { useState } from "react";

/**
 * Linha com área para uma série no tempo (ex.: valor aplicado). Linha de 2px que não
 * distorce com a largura, área translúcida, grade discreta, guia vertical e dica no
 * hover e no foco, e tabela para leitor de tela. Textos vêm prontos de quem chama.
 */
export type AreaPoint = { key: string; label: string; title: string; value: number; text: string };

const MAX_LABELS = 6;
const TOP_PADDING = 0.08;

export function AreaChart({
  points,
  ariaLabel,
  seriesName,
  formatTick,
  heightClass = "h-48",
}: {
  points: AreaPoint[];
  ariaLabel: string;
  seriesName: string;
  formatTick: (value: number) => string;
  heightClass?: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  if (points.length === 0) return null;

  const max = Math.max(...points.map((p) => p.value), 1);
  const ceiling = max * (1 + TOP_PADDING);
  const x = (index: number) => (points.length === 1 ? 50 : (index / (points.length - 1)) * 100);
  const y = (value: number) => 100 - (value / ceiling) * 100;
  const line = points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i)},${y(p.value)}`).join(" ");
  const area = `${line} L${x(points.length - 1)},100 L${x(0)},100 Z`;
  const step = Math.ceil(points.length / MAX_LABELS);
  const current = active === null ? null : points[active];

  return (
    <figure aria-label={ariaLabel} className="flex flex-col gap-3">
      <div className={`relative ${heightClass}`} onMouseLeave={() => setActive(null)}>
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {[0, 0.5, 1].map((fraction) => (
            <div
              key={fraction}
              className="absolute inset-x-0"
              style={{ top: `${y(max * (1 - fraction))}%` }}
            >
              <div
                className={`mr-[4.5rem] border-t ${fraction === 1 ? "border-muted/50" : "border-line border-dashed"}`}
              />
              <span className="text-muted absolute right-0 w-[4.25rem] -translate-y-1/2 text-right text-[11px] tabular-nums">
                {formatTick(max * (1 - fraction))}
              </span>
            </div>
          ))}
        </div>
        <div className="absolute inset-0 pr-[4.5rem]">
          <svg
            aria-hidden="true"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="text-chart h-full w-full overflow-visible"
          >
            {points.length === 1 && (
              // Um mês só: sem linha para traçar, mostra o ponto.
              <circle cx={50} cy={y(points[0].value)} r={1.5} fill="currentColor" />
            )}
            <path d={area} fill="currentColor" opacity={0.12} />
            <path
              d={line}
              fill="none"
              stroke="currentColor"
              strokeWidth={2}
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
          </svg>
          {current && active !== null && (
            <>
              <div
                aria-hidden="true"
                className="border-muted/60 pointer-events-none absolute inset-y-0 border-l"
                style={{ left: `${x(active)}%` }}
              />
              <span
                aria-hidden="true"
                className="bg-chart ring-surface pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2"
                style={{ left: `${x(active)}%`, top: `${y(current.value)}%` }}
              />
            </>
          )}
          <ol
            className="absolute inset-0 grid"
            style={{ gridTemplateColumns: `repeat(${points.length}, minmax(0, 1fr))` }}
          >
            {points.map((point, index) => (
              <li key={point.key}>
                <button
                  type="button"
                  aria-label={`${point.title}: ${point.text}`}
                  onMouseEnter={() => setActive(index)}
                  onFocus={() => setActive(index)}
                  onBlur={() => setActive(null)}
                  className="focus-visible:outline-brand h-full w-full rounded-md focus-visible:outline-2"
                />
              </li>
            ))}
          </ol>
          {current && active !== null && (
            <div
              role="status"
              className="bg-ink text-bg pointer-events-none absolute -top-2 z-10 min-w-32 -translate-x-1/2 -translate-y-full rounded-lg px-3 py-2 text-xs shadow-lg"
              style={{ left: `clamp(4rem, ${x(active)}%, calc(100% - 4rem))` }}
            >
              <p className="font-semibold">{current.title}</p>
              <p className="mt-0.5 flex gap-3 tabular-nums">
                <span className="opacity-80">{seriesName}</span>
                <span className="ml-auto font-medium">{current.text}</span>
              </p>
            </div>
          )}
        </div>
      </div>
      <ol
        aria-hidden="true"
        className="text-muted grid pr-[4.5rem] text-xs"
        style={{ gridTemplateColumns: `repeat(${points.length}, minmax(0, 1fr))` }}
      >
        {points.map((point, index) => (
          <li key={point.key} className="text-center whitespace-nowrap">
            {(points.length - 1 - index) % step === 0 ? point.label : ""}
          </li>
        ))}
      </ol>
      <table className="sr-only">
        <caption>{ariaLabel}</caption>
        <thead>
          <tr>
            <th scope="col">Mês</th>
            <th scope="col">{seriesName}</th>
          </tr>
        </thead>
        <tbody>
          {points.map((point) => (
            <tr key={point.key}>
              <th scope="row">{point.title}</th>
              <td>{point.text}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}

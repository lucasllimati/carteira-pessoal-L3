"use client";

import { useRef, useState } from "react";

import { labelIndexes, pointAt } from "@/lib/analysis";

/**
 * Evolução de duas séries no mesmo eixo de dinheiro: valor de mercado (área com linha,
 * `--series-1`) e valor aplicado (linha, `--series-2`). Feito para séries longas (um
 * ponto por pregão): um único alvo interativo (o mouse escolhe o dia mais próximo; as
 * setas andam um pregão, PageUp/PageDown um mês, Home/End as pontas), guia vertical com
 * os dois pontos, dica e uma tabela para leitor de tela (um fechamento por mês quando
 * a série é longa). Números prontos para desenhar e textos já formatados (ou ocultos)
 * vêm de quem chama; o gráfico não faz conta com dinheiro.
 */
export type ValueChartPoint = {
  /** Data AAAA-MM-DD (agrupa a tabela por mês). */
  key: string;
  label: string;
  title: string;
  market: number;
  invested: number;
  marketText: string;
  investedText: string;
  extraText?: string;
};

// Cabem sem encostar em 360 px (rótulos como "set/26").
const MAX_LABELS = 4;
const TOP_PADDING = 0.08;
const PAGE = 21; // ~ um mês de pregões
const TABLE_DAILY_LIMIT = 60; // acima disso, a tabela resume um ponto por mês

export function ValueChart({
  points,
  ariaLabel,
  formatTick,
  extraName,
  heightClass = "h-56",
}: {
  points: ValueChartPoint[];
  ariaLabel: string;
  formatTick: (value: number) => string;
  /** Nome da linha extra da dica (ex.: proventos acumulados). */
  extraName?: string;
  heightClass?: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const area = useRef<HTMLDivElement>(null);
  if (points.length === 0) return null;

  const last = points.length - 1;
  const max = Math.max(...points.flatMap((p) => [p.market, p.invested]), 1);
  const ceiling = max * (1 + TOP_PADDING);
  const x = (index: number) => (points.length === 1 ? 50 : (index / last) * 100);
  const y = (value: number) => 100 - (Math.max(value, 0) / ceiling) * 100;
  const path = (pick: (p: ValueChartPoint) => number) =>
    points.map((p, i) => `${i === 0 ? "M" : "L"}${x(i)},${y(pick(p))}`).join(" ");
  const market = path((p) => p.market);
  const invested = path((p) => p.invested);
  const fill = `${market} L${x(last)},100 L${x(0)},100 Z`;
  const current = active === null ? null : points[active];
  const summary = (p: ValueChartPoint) =>
    `${p.title}: mercado ${p.marketText}, aplicado ${p.investedText}`;

  const fromPointer = (clientX: number) => {
    const box = area.current?.getBoundingClientRect();
    if (!box || box.width === 0) return;
    setActive(pointAt((clientX - box.left) / box.width, points.length));
  };
  const onKey = (event: React.KeyboardEvent) => {
    const from = active ?? last;
    const moves: Record<string, number> = {
      ArrowLeft: from - 1,
      ArrowRight: from + 1,
      PageUp: from - PAGE,
      PageDown: from + PAGE,
      Home: 0,
      End: last,
    };
    if (!(event.key in moves)) return;
    event.preventDefault();
    setActive(Math.min(last, Math.max(0, moves[event.key])));
  };

  const rows =
    points.length > TABLE_DAILY_LIMIT
      ? points.filter((p, i) => i === last || points[i + 1].key.slice(0, 7) !== p.key.slice(0, 7))
      : points;

  return (
    <figure aria-label={ariaLabel} className="flex flex-col gap-3">
      <ul className="text-muted flex flex-wrap gap-x-5 gap-y-1 text-xs" aria-hidden="true">
        <li className="flex items-center gap-2">
          <span className="bg-series-1 h-2.5 w-4 rounded-sm" />
          Valor de mercado
        </li>
        <li className="flex items-center gap-2">
          <span className="bg-series-2 h-0.5 w-4 rounded-full" />
          Valor aplicado
        </li>
      </ul>
      <div className={`relative ${heightClass}`}>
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
        <div className="absolute inset-y-0 right-[4.5rem] left-0">
          <svg
            aria-hidden="true"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="h-full w-full overflow-visible"
          >
            <path d={fill} className="fill-series-1" opacity={0.12} />
            <path
              d={market}
              fill="none"
              className="stroke-series-1"
              strokeWidth={2}
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
            <path
              d={invested}
              fill="none"
              className="stroke-series-2"
              strokeWidth={2}
              strokeLinejoin="round"
              vectorEffect="non-scaling-stroke"
            />
            {points.length === 1 && (
              <>
                <circle cx={50} cy={y(points[0].market)} r={1.5} className="fill-series-1" />
                <circle cx={50} cy={y(points[0].invested)} r={1.5} className="fill-series-2" />
              </>
            )}
          </svg>
          {current && active !== null && (
            <>
              <div
                aria-hidden="true"
                className="border-muted/60 pointer-events-none absolute inset-y-0 border-l"
                style={{ left: `${x(active)}%` }}
              />
              {[
                { value: current.market, tone: "bg-series-1" },
                { value: current.invested, tone: "bg-series-2" },
              ].map(({ value, tone }) => (
                <span
                  key={tone}
                  aria-hidden="true"
                  className={`${tone} ring-surface pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2`}
                  style={{ left: `${x(active)}%`, top: `${y(value)}%` }}
                />
              ))}
            </>
          )}
          {/* Um alvo só, mesmo com mil pontos: o ponteiro escolhe o dia mais próximo. */}
          <div
            ref={area}
            role="slider"
            tabIndex={0}
            aria-label={`${ariaLabel}. Use as setas para andar pelos dias.`}
            aria-valuemin={0}
            aria-valuemax={last}
            aria-valuenow={active ?? last}
            aria-valuetext={summary(points[active ?? last])}
            onPointerMove={(event) => fromPointer(event.clientX)}
            onPointerDown={(event) => fromPointer(event.clientX)}
            onPointerLeave={() => setActive(null)}
            onFocus={() => setActive((value) => value ?? last)}
            onBlur={() => setActive(null)}
            onKeyDown={onKey}
            className="focus-visible:outline-brand absolute inset-0 cursor-crosshair touch-pan-y rounded-md focus-visible:outline-2"
          />
          {current && active !== null && (
            <div
              role="status"
              className="bg-ink text-bg pointer-events-none absolute -top-2 z-10 min-w-44 -translate-x-1/2 -translate-y-full rounded-lg px-3 py-2 text-xs shadow-lg"
              style={{ left: `clamp(5.5rem, ${x(active)}%, calc(100% - 5.5rem))` }}
            >
              <p className="font-semibold">{current.title}</p>
              <TooltipRow name="Mercado" value={current.marketText} />
              <TooltipRow name="Aplicado" value={current.investedText} />
              {extraName && current.extraText && (
                <TooltipRow name={extraName} value={current.extraText} />
              )}
            </div>
          )}
        </div>
      </div>
      <div aria-hidden="true" className="text-muted relative mr-[4.5rem] h-4 text-xs">
        {labelIndexes(points.length, MAX_LABELS).map((index) => (
          <span
            key={points[index].key}
            className="absolute whitespace-nowrap"
            style={{
              left: `${x(index)}%`,
              transform: `translateX(${index === 0 ? "0" : index === last ? "-100%" : "-50%"})`,
            }}
          >
            {points[index].label}
          </span>
        ))}
      </div>
      {/* Tabela ignora width: 1px; o div sr-only a recorta (sem rolagem lateral em 360 px). */}
      <div className="sr-only">
        <table>
          <caption>
            {ariaLabel}
            {rows !== points ? " (um ponto por mês; o gráfico tem todos os pregões)" : ""}
          </caption>
          <thead>
            <tr>
              <th scope="col">Data</th>
              <th scope="col">Valor de mercado</th>
              <th scope="col">Valor aplicado</th>
              {extraName && <th scope="col">{extraName}</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((point) => (
              <tr key={point.key}>
                <th scope="row">{point.title}</th>
                <td>{point.marketText}</td>
                <td>{point.investedText}</td>
                {extraName && <td>{point.extraText ?? ""}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}

function TooltipRow({ name, value }: { name: string; value: string }) {
  return (
    <p className="mt-0.5 flex gap-3 tabular-nums">
      <span className="opacity-80">{name}</span>
      <span className="ml-auto font-medium">{value}</span>
    </p>
  );
}

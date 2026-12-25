"use client";

import { useMemo, useRef, useState } from "react";

import { dayNumber, labelIndexes, nearestDay, pointAt } from "@/lib/analysis";

/**
 * Uma curva calculada (linha `--series-1`, tracejada depois de hoje) com os valores reais
 * conhecidos em bolinhas (`--series-2`). O eixo x é de datas e o y não começa no zero, para
 * a diferença entre os dois aparecer. Um alvo só, com papel de slider, como no `ValueChart`:
 * a dica mostra a curva e, no dia que tem, o real e a diferença. Números prontos para
 * desenhar e textos já formatados (ou ocultos) vêm de quem chama.
 */
export type CurveChartPoint = {
  /** Data AAAA-MM-DD. */
  key: string;
  label: string;
  title: string;
  /** `null` = a curva não vale nesse dia (depois do vencimento). */
  curve: number | null;
  curveText: string;
  real?: { value: number; text: string; gapText: string };
};

const MAX_LABELS = 4;
const PADDING = 0.08;
const PAGE_DAYS = 365;

export function CurveChart({
  points,
  today,
  ariaLabel,
  names,
  formatTick,
}: {
  points: CurveChartPoint[];
  /** Depois deste dia, a linha é tracejada. */
  today: string;
  ariaLabel: string;
  names: { curve: string; real: string; gap: string };
  formatTick: (value: number) => string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const area = useRef<HTMLDivElement>(null);

  const drawing = useMemo(() => {
    const days = points.map((p) => dayNumber(p.key));
    const span = days.length > 1 ? days[days.length - 1] - days[0] : 0;
    const x = (day: number) => (span === 0 ? 50 : ((day - days[0]) / span) * 100);
    const values = points.flatMap((p) => [
      ...(p.curve === null ? [] : [p.curve]),
      ...(p.real ? [p.real.value] : []),
    ]);
    const high = Math.max(...values, 0);
    const low = Math.min(...values, high);
    const room = (high - low || high || 1) * PADDING;
    const floor = Math.max(low - room, 0);
    const ceiling = high + room;
    const y = (value: number) => 100 - ((value - floor) / (ceiling - floor)) * 100;
    const path = (keep: (key: string) => boolean) =>
      points
        .flatMap((p, i) => (p.curve !== null && keep(p.key) ? [`${x(days[i])},${y(p.curve)}`] : []))
        .map((at, i) => `${i === 0 ? "M" : "L"}${at}`)
        .join(" ");
    return {
      days,
      xs: days.map(x),
      y,
      ticks: [high, (high + low) / 2, low],
      past: path((key) => key <= today),
      future: path((key) => key >= today),
      now: x(dayNumber(today)),
      labels: labelIndexes(days, MAX_LABELS),
    };
  }, [points, today]);

  if (points.length === 0) return null;

  const last = points.length - 1;
  const { days, xs, y } = drawing;
  const todayInside = points[0].key < today && today < points[last].key;
  const start = Math.max(
    points.findLastIndex((p) => p.key <= today),
    0,
  );
  const current = active === null ? null : points[active];
  const summary = (p: CurveChartPoint) =>
    `${p.title}: ${names.curve} ${p.curveText}` +
    (p.real ? `, ${names.real} ${p.real.text}, ${names.gap} ${p.real.gapText}` : "");

  const fromPointer = (clientX: number) => {
    const box = area.current?.getBoundingClientRect();
    if (!box || box.width === 0) return;
    setActive(pointAt((clientX - box.left) / box.width, days));
  };
  const onKey = (event: React.KeyboardEvent) => {
    const from = active ?? start;
    const moves: Record<string, number> = {
      ArrowRight: from + 1,
      ArrowUp: from + 1,
      ArrowLeft: from - 1,
      ArrowDown: from - 1,
      PageUp: nearestDay(days, days[from] + PAGE_DAYS),
      PageDown: nearestDay(days, days[from] - PAGE_DAYS),
      Home: 0,
      End: last,
    };
    if (!(event.key in moves)) return;
    event.preventDefault();
    setActive(Math.min(last, Math.max(0, moves[event.key])));
  };

  return (
    <figure aria-label={ariaLabel} className="flex flex-col gap-3">
      <ul className="text-muted flex flex-wrap gap-x-5 gap-y-1 text-xs" aria-hidden="true">
        <li className="flex items-center gap-2">
          <span className="bg-series-1 h-0.5 w-4 rounded-full" />
          {names.curve}
        </li>
        {todayInside && (
          <li className="flex items-center gap-2">
            <span className="border-series-1 w-4 border-t-2 border-dashed" />
            Daqui para a frente
          </li>
        )}
        {points.some((p) => p.real) && (
          <li className="flex items-center gap-2">
            <span className="bg-series-2 size-2.5 rounded-full" />
            {names.real}
          </li>
        )}
      </ul>
      <div className="relative h-52">
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {drawing.ticks.map((tick, index) => (
            <div key={index} className="absolute inset-x-0" style={{ top: `${y(tick)}%` }}>
              <div className="border-line mr-[4.5rem] border-t border-dashed" />
              <span className="text-muted absolute right-0 w-[4.25rem] -translate-y-1/2 text-right text-xs tabular-nums">
                {formatTick(tick)}
              </span>
            </div>
          ))}
        </div>
        <div className="absolute inset-y-0 right-[4.5rem] left-0">
          {todayInside && (
            <div
              aria-hidden="true"
              className="border-muted/50 pointer-events-none absolute inset-y-0 border-l"
              style={{ left: `${drawing.now}%` }}
            />
          )}
          <svg
            aria-hidden="true"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="h-full w-full overflow-visible"
          >
            {[drawing.past, drawing.future].map((d, index) => (
              <path
                key={index}
                d={d}
                fill="none"
                className="stroke-series-1"
                strokeWidth={2}
                strokeDasharray={index === 1 ? "5 4" : undefined}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          {points.map(
            (point, index) =>
              point.real && (
                <span
                  key={point.key}
                  aria-hidden="true"
                  className="bg-series-2 ring-mist pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2"
                  style={{ left: `${xs[index]}%`, top: `${y(point.real.value)}%` }}
                />
              ),
          )}
          {current && active !== null && (
            <>
              <div
                aria-hidden="true"
                className="border-muted/60 pointer-events-none absolute inset-y-0 border-l"
                style={{ left: `${xs[active]}%` }}
              />
              {current.curve !== null && (
                <span
                  aria-hidden="true"
                  className="bg-series-1 ring-mist pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2"
                  style={{ left: `${xs[active]}%`, top: `${y(current.curve)}%` }}
                />
              )}
            </>
          )}
          <div
            ref={area}
            role="slider"
            tabIndex={0}
            aria-label={`${ariaLabel}. Use as setas para andar pelas datas.`}
            aria-valuemin={0}
            aria-valuemax={last}
            aria-valuenow={active ?? start}
            aria-valuetext={summary(points[active ?? start])}
            onPointerMove={(event) => fromPointer(event.clientX)}
            onPointerDown={(event) => fromPointer(event.clientX)}
            onPointerLeave={() => {
              if (document.activeElement !== area.current) setActive(null);
            }}
            onFocus={() => setActive((value) => value ?? start)}
            onBlur={() => setActive(null)}
            onKeyDown={onKey}
            className="focus-visible:outline-brand absolute inset-0 cursor-crosshair touch-pan-y rounded-md focus-visible:outline-2"
          />
          {current && active !== null && (
            <div
              aria-hidden="true"
              // Do lado livre: a dica não tapa o ponto escolhido.
              className={`bg-ink text-bg pointer-events-none absolute z-10 min-w-44 -translate-x-1/2 rounded-lg px-3 py-2 text-xs shadow-lg ${
                y(current.curve ?? current.real?.value ?? 0) < 50 ? "bottom-1" : "top-1"
              }`}
              style={{ left: `clamp(5.5rem, ${xs[active]}%, calc(100% - 5.5rem))` }}
            >
              <p className="font-semibold">{current.title}</p>
              <TooltipRow name={names.curve} value={current.curveText} />
              {current.real && (
                <>
                  <TooltipRow name={names.real} value={current.real.text} />
                  <TooltipRow name={names.gap} value={current.real.gapText} />
                </>
              )}
            </div>
          )}
        </div>
      </div>
      <div aria-hidden="true" className="text-muted relative mr-[4.5rem] h-4 text-xs">
        {drawing.labels.map((index) => (
          <span
            key={points[index].key}
            className="absolute whitespace-nowrap"
            style={{
              left: `${xs[index]}%`,
              transform: `translateX(${index === 0 ? "0" : index === last ? "-100%" : "-50%"})`,
            }}
          >
            {points[index].label}
          </span>
        ))}
      </div>
      <div className="sr-only">
        <table>
          <caption>{ariaLabel}</caption>
          <thead>
            <tr>
              <th scope="col">Data</th>
              <th scope="col">{names.curve}</th>
              <th scope="col">{names.real}</th>
              <th scope="col">{names.gap}</th>
            </tr>
          </thead>
          <tbody>
            {points.map((point) => (
              <tr key={point.key}>
                <th scope="row">{point.title}</th>
                <td>{point.curveText}</td>
                <td>{point.real?.text ?? ""}</td>
                <td>{point.real?.gapText ?? ""}</td>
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

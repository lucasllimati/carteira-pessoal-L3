"use client";

import { useMemo, useRef, useState } from "react";

import { dayNumber, labelIndexes, nearestDay, pointAt } from "@/lib/analysis";

/**
 * Várias séries em base 100 no mesmo eixo (skill dataviz: um eixo só, legenda sempre,
 * cor fixa por série, linhas finas e a principal mais grossa). O eixo x é de datas; o y
 * vai do menor ao maior índice com folga, rotulado como "% desde o início". Mesmo padrão
 * de interação do `ValueChart`: um alvo com papel de slider (ponteiro e setas), guia
 * vertical com os pontos, dica e uma tabela para leitor de tela (um ponto por mês quando
 * a série é longa). Série com `null` num dia não tem dado ali (o traço é interrompido).
 */
export type IndexSeries = {
  key: string;
  name: string;
  color: string;
  /** A série principal (a carteira): traço mais grosso. */
  main?: boolean;
  values: (number | null)[];
  texts: string[];
};

const MAX_LABELS = 4;
const PAD = 0.08;
const PAGE_DAYS = 30;
const TABLE_DAILY_LIMIT = 60;

function pctTick(value: number): string {
  const pct = value - 100;
  const text = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 0 }).format(pct);
  return `${pct > 0 ? "+" : ""}${text}%`;
}

export function IndexChart({
  dates,
  labels,
  titles,
  series,
  ariaLabel,
  heightClass = "h-64",
}: {
  /** AAAA-MM-DD de cada ponto. */
  dates: string[];
  labels: string[];
  titles: string[];
  series: IndexSeries[];
  ariaLabel: string;
  heightClass?: string;
}) {
  const [active, setActive] = useState<number | null>(null);
  const area = useRef<HTMLDivElement>(null);

  const drawing = useMemo(() => {
    const days = dates.map(dayNumber);
    const span = days.length > 1 ? days[days.length - 1] - days[0] : 0;
    const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
    const low = Math.min(100, ...all);
    const high = Math.max(100, ...all);
    const range = Math.max(high - low, 1);
    const top = high + range * PAD;
    const bottom = low - range * PAD;
    const xs = days.map((day) => (span === 0 ? 50 : ((day - days[0]) / span) * 100));
    const y = (value: number) => ((top - value) / (top - bottom)) * 100;
    const paths = series.map((s) => {
      let d = "";
      let open = false;
      s.values.forEach((v, i) => {
        if (v === null) {
          open = false;
          return;
        }
        d += `${open ? "L" : "M"}${xs[i]},${y(v)} `;
        open = true;
      });
      return d.trim();
    });
    const last = dates.length - 1;
    const rows =
      dates.length > TABLE_DAILY_LIMIT
        ? dates
            .map((_, i) => i)
            .filter((i) => i === last || dates[i + 1].slice(0, 7) !== dates[i].slice(0, 7))
        : dates.map((_, i) => i);
    // O 100 (0%) sempre; o maior e o menor só quando não encostam nele (rótulos sobrepostos).
    const room = (top - bottom) * 0.12;
    const ticks = [...(high - 100 > room ? [high] : []), 100, ...(100 - low > room ? [low] : [])];
    return { days, xs, y, paths, labels: labelIndexes(days, MAX_LABELS), rows, ticks };
  }, [dates, series]);

  if (dates.length === 0) return null;

  const last = dates.length - 1;
  const { days, xs, y } = drawing;
  const summary = (i: number) =>
    `${titles[i]}: ${series.map((s) => `${s.name} ${s.texts[i]}`).join(", ")}`;
  const fromPointer = (clientX: number) => {
    const box = area.current?.getBoundingClientRect();
    if (!box || box.width === 0) return;
    setActive(pointAt((clientX - box.left) / box.width, days));
  };
  const onKey = (event: React.KeyboardEvent) => {
    const from = active ?? last;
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
        {series.map((s) => (
          <li key={s.key} className="flex items-center gap-2">
            <span
              className={`w-4 rounded-full ${s.main ? "h-1" : "h-0.5"}`}
              style={{ background: s.color }}
            />
            {s.name}
          </li>
        ))}
      </ul>
      <div className={`relative ${heightClass}`}>
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {drawing.ticks.map((value) => (
            <div key={value} className="absolute inset-x-0" style={{ top: `${y(value)}%` }}>
              <div
                className={`mr-[3.5rem] border-t ${value === 100 ? "border-muted/50" : "border-line border-dashed"}`}
              />
              <span className="text-muted absolute right-0 w-[3.25rem] -translate-y-1/2 text-right text-[11px] tabular-nums">
                {pctTick(value)}
              </span>
            </div>
          ))}
        </div>
        <div className="absolute inset-y-0 right-[3.5rem] left-0">
          <svg
            aria-hidden="true"
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
            className="h-full w-full overflow-visible"
          >
            {series.map((s, i) => (
              <path
                key={s.key}
                d={drawing.paths[i]}
                fill="none"
                stroke={s.color}
                strokeWidth={s.main ? 2.5 : 1.5}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          {active !== null && (
            <>
              <div
                aria-hidden="true"
                className="border-muted/60 pointer-events-none absolute inset-y-0 border-l"
                style={{ left: `${xs[active]}%` }}
              />
              {series.map((s) => {
                const value = s.values[active];
                return value === null ? null : (
                  <span
                    key={s.key}
                    aria-hidden="true"
                    className="ring-surface pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2"
                    style={{ left: `${xs[active]}%`, top: `${y(value)}%`, background: s.color }}
                  />
                );
              })}
            </>
          )}
          <div
            ref={area}
            role="slider"
            tabIndex={0}
            aria-label={`${ariaLabel}. Use as setas para andar pelos dias.`}
            aria-valuemin={0}
            aria-valuemax={last}
            aria-valuenow={active ?? last}
            aria-valuetext={summary(active ?? last)}
            onPointerMove={(event) => fromPointer(event.clientX)}
            onPointerDown={(event) => fromPointer(event.clientX)}
            onPointerLeave={() => {
              if (document.activeElement !== area.current) setActive(null);
            }}
            onFocus={() => setActive((value) => value ?? last)}
            onBlur={() => setActive(null)}
            onKeyDown={onKey}
            className="focus-visible:outline-brand absolute inset-0 cursor-crosshair touch-pan-y rounded-md focus-visible:outline-2"
          />
          {active !== null && (
            <div
              aria-hidden="true"
              className="bg-ink text-bg pointer-events-none absolute -top-2 z-10 min-w-44 -translate-x-1/2 -translate-y-full rounded-lg px-3 py-2 text-xs shadow-lg"
              style={{ left: `clamp(5.5rem, ${xs[active]}%, calc(100% - 5.5rem))` }}
            >
              <p className="font-semibold">{titles[active]}</p>
              {series.map((s) => (
                <p key={s.key} className="mt-0.5 flex items-center gap-2 tabular-nums">
                  <span className="size-2 rounded-sm" style={{ background: s.color }} />
                  <span className="opacity-80">{s.name}</span>
                  <span className="ml-auto font-medium">{s.texts[active]}</span>
                </p>
              ))}
            </div>
          )}
        </div>
      </div>
      <div aria-hidden="true" className="text-muted relative mr-[3.5rem] h-4 text-xs">
        {drawing.labels.map((index) => (
          <span
            key={dates[index]}
            className="absolute whitespace-nowrap"
            style={{
              left: `${xs[index]}%`,
              transform: `translateX(${index === 0 ? "0" : index === last ? "-100%" : "-50%"})`,
            }}
          >
            {labels[index]}
          </span>
        ))}
      </div>
      <div className="sr-only">
        <table>
          <caption>
            {ariaLabel}
            {drawing.rows.length !== dates.length ? " (um ponto por mês)" : ""}
          </caption>
          <thead>
            <tr>
              <th scope="col">Data</th>
              {series.map((s) => (
                <th key={s.key} scope="col">
                  {s.name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {drawing.rows.map((i) => (
              <tr key={dates[i]}>
                <th scope="row">{titles[i]}</th>
                {series.map((s) => (
                  <td key={s.key}>{s.texts[i]}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}

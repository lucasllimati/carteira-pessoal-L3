"use client";

import { useMemo, useRef, useState } from "react";

import { dayNumber, labelIndexes, nearestDay, pointAt } from "@/lib/analysis";

import { ChartHead, indexHelp } from "./chart-help";
import { ChartLegend, useLegend } from "./chart-legend";
import { CHART_FIGURE, ChartTip, ChartTipStrip, type Tip, type TipRow } from "./chart-tip";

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
  /** Só bolinhas, sem traço: valores soltos no tempo (cada conversão de dólar). */
  dots?: boolean;
  values: (number | null)[];
  texts: string[];
};

const POINTS = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
  signDisplay: "exceptZero",
});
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
  series: given,
  ariaLabel,
  heightClass = "h-64",
  baseline = 100,
  formatTick = pctTick,
  band,
  help,
  rangeFloor = 1,
}: {
  /** AAAA-MM-DD de cada ponto. */
  dates: string[];
  labels: string[];
  titles: string[];
  series: IndexSeries[];
  ariaLabel: string;
  heightClass?: string;
  /** Linha de referência do eixo: 100 no índice, 0 em dinheiro (simulador). */
  baseline?: number;
  formatTick?: (value: number) => string;
  /** Pinta a área entre duas séries (as chaves de baixo e de cima), sem buracos nelas. */
  band?: [string, string];
  /** Como ler, quando o texto padrão não serve. */
  help?: string[];
  /** Menor altura do eixo: um preço que anda centavos precisa de menos que 1. */
  rangeFloor?: number;
}) {
  const [active, setActive] = useState<number | null>(null);
  const area = useRef<HTMLDivElement>(null);
  const legend = useLegend(given.map((s) => s.key));
  // Em texto, para o desenho só se refazer quando a escolha muda.
  const shown = given.map((s) => (legend.isOn(s.key) ? "1" : "0")).join("");
  const series = useMemo(() => given.filter((_, i) => shown[i] === "1"), [given, shown]);

  const drawing = useMemo(() => {
    const days = dates.map(dayNumber);
    const span = days.length > 1 ? days[days.length - 1] - days[0] : 0;
    const all = series.flatMap((s) => s.values.filter((v): v is number => v !== null));
    const low = Math.min(baseline, ...all);
    const high = Math.max(baseline, ...all);
    const range = Math.max(high - low, rangeFloor);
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
    const [under, over] = (band ?? []).map((key) => series.find((s) => s.key === key));
    const edge = (values: (number | null)[]) => values.map((v, i) => `${xs[i]},${y(v ?? 0)}`);
    const area =
      under && over
        ? `M${[...edge(over.values), ...edge(under.values).reverse()].join(" L")} Z`
        : null;
    const last = dates.length - 1;
    const rows =
      dates.length > TABLE_DAILY_LIMIT
        ? dates
            .map((_, i) => i)
            .filter((i) => i === last || dates[i + 1].slice(0, 7) !== dates[i].slice(0, 7))
        : dates.map((_, i) => i);
    // A linha de referência sempre; o maior e o menor só quando não encostam nele (rótulos sobrepostos).
    const room = (top - bottom) * 0.12;
    const ticks = [
      ...(high - baseline > room ? [high] : []),
      baseline,
      ...(baseline - low > room ? [low] : []),
    ];
    return { days, xs, y, paths, area, labels: labelIndexes(days, MAX_LABELS), rows, ticks };
  }, [dates, series, baseline, band, rangeFloor]);

  if (dates.length === 0) return null;

  const last = dates.length - 1;
  const { days, xs, y } = drawing;
  const main = series.find((s) => s.main);
  const percent = formatTick === pctTick;
  /** Quanto a principal está à frente da primeira comparação: em base 100, pontos percentuais. */
  const lead = (i: number) => {
    const other = series.find((s) => !s.main);
    const [mine, theirs] = [main?.values[i] ?? null, other?.values[i] ?? null];
    if (!percent || !other || mine === null || theirs === null || i === 0) return [];
    if (main?.texts[i].includes("•")) return [];
    return [
      { name: `Diferença para ${other.name}`, value: `${POINTS.format(mine - theirs)} p.p.` },
    ];
  };
  const summary = (i: number) =>
    `${titles[i]}: ${series.map((s) => `${s.name} ${s.texts[i]}`).join(", ")}`;
  const tipOf = (i: number): Tip => ({
    title: titles[i],
    // A série principal vem primeiro: é a linha em destaque da caixinha.
    rows: [...series]
      .sort((a, b) => Number(b.main ?? false) - Number(a.main ?? false))
      .map((s): TipRow => ({ name: s.name, value: s.texts[i], color: s.color }))
      .concat(lead(i)),
  });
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
    <figure aria-label={ariaLabel} className={CHART_FIGURE}>
      <ChartHead lines={help ?? indexHelp(percent, main?.name)}>
        <ChartLegend
          legend={legend}
          items={given.map((s) => ({
            key: s.key,
            name: s.name,
            mark: (
              <span
                aria-hidden="true"
                className={`rounded-full ${s.dots ? "size-2.5" : s.main ? "h-1 w-4" : "h-0.5 w-4"}`}
                style={{ background: s.color }}
              />
            ),
          }))}
        />
      </ChartHead>
      <div className={`relative ${heightClass}`}>
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {drawing.ticks.map((value) => (
            <div key={value} className="absolute inset-x-0" style={{ top: `${y(value)}%` }}>
              <div
                className={`mr-[3.5rem] border-t ${value === baseline ? "border-muted/50" : "border-line border-dashed"}`}
              />
              <span className="text-muted absolute right-0 min-w-[3.25rem] -translate-y-1/2 text-right text-xs whitespace-nowrap tabular-nums">
                {formatTick(value)}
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
            {drawing.area && <path d={drawing.area} fill="var(--cat-1)" fillOpacity={0.14} />}
            {series.map((s, i) => (
              <path
                key={s.key}
                d={s.dots ? "" : drawing.paths[i]}
                fill="none"
                stroke={s.color}
                strokeWidth={s.main ? 2.5 : 1.5}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
          {series
            .filter((s) => s.dots)
            .flatMap((s) =>
              s.values.map((value, i) =>
                value === null ? null : (
                  <span
                    key={`${s.key}-${dates[i]}`}
                    aria-hidden="true"
                    className="ring-surface pointer-events-none absolute size-2 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2"
                    style={{ left: `${xs[i]}%`, top: `${y(value)}%`, background: s.color }}
                  />
                ),
              ),
            )}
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
          {active !== null && <ChartTip tip={tipOf(active)} x={xs[active]} />}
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
      <ChartTipStrip tip={tipOf(active ?? last)} />
      <div className="sr-only">
        <table>
          <caption>
            {ariaLabel}
            {drawing.rows.length !== dates.length ? " (um ponto por mês)" : ""}
          </caption>
          <thead>
            <tr>
              <th scope="col">Data</th>
              {given.map((s) => (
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
                {given.map((s) => (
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

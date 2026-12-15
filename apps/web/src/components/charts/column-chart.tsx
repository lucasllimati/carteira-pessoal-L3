"use client";

import { useState } from "react";

/**
 * Colunas por mês (skill dataviz): marcas finas com ponta arredondada de 4px ancoradas
 * na linha de base, grade discreta, dica no hover e no foco do teclado, legenda quando
 * há duas séries e uma tabela para leitor de tela. Com `diverging`, a segunda série
 * desce abaixo do eixo (ex.: compras para cima, vendas para baixo), na mesma escala.
 * Com `stacked`, a segunda série sobe em cima da primeira (2px de espaço entre elas); com
 * `markers`, um traço horizontal por coluna marca uma referência (ex.: o orçamento do
 * mês), descrito pela série de `kind: "mark"`.
 * Os números chegam prontos para desenhar; os textos (já formatados, ou ocultos)
 * vêm de quem chama.
 */
export type ChartSeries = { name: string; colorClass: string; kind?: "bar" | "mark" };
export type ChartColumn = {
  key: string;
  label: string;
  title: string;
  values: number[];
  texts: string[];
  /** Linhas a mais da dica, na ordem de `extraNames` (não são desenhadas). */
  extras?: string[];
};

const MAX_LABELS = 7;
// Tetos "redondos" e próximos do maior valor: com 1,2 mil, o eixo vai a 1,5 mil, não a 2 mil.
const CEILINGS = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];

function niceCeiling(value: number): number {
  if (value <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(value));
  const step = CEILINGS.find((candidate) => candidate * power >= value) ?? 10;
  return step * power;
}

/** Onde fica o valor escrito: logo acima da coluna; se o traço de referência está colado
 * ao topo dela, acima do traço (para o texto não cair em cima da linha). */
function labelBase(top: number, marker: number | null, span: number): number {
  if (marker === null) return top;
  return marker >= top - span * 0.04 && marker - top < span * 0.1 ? marker : top;
}

export function ColumnChart({
  columns,
  series,
  ariaLabel,
  formatTick,
  diverging = false,
  stacked = false,
  markers,
  heightClass = "h-56",
  barClass = "max-w-7",
  maxLabels = MAX_LABELS,
  valueLabels,
  extraNames = [],
  hidden = false,
}: {
  columns: ChartColumn[];
  series: ChartSeries[];
  ariaLabel: string;
  formatTick: (value: number) => string;
  diverging?: boolean;
  stacked?: boolean;
  /** Um valor por coluna (null = sem traço), na mesma escala das colunas. */
  markers?: (number | null)[];
  heightClass?: string;
  /** Largura máxima da barra (gráficos largos pedem barras mais cheias). */
  barClass?: string;
  /** Quantos rótulos no eixo X antes de pular meses (em tela estreita, sempre metade). */
  maxLabels?: number;
  /** Texto escrito sobre a coluna (seletivo: o maior, o atual); null = nada. */
  valueLabels?: (string | null)[];
  /** Nomes das linhas a mais da dica e da tabela (ex.: "Saldo do mês"). */
  extraNames?: string[];
  /** "Ocultar valores": a altura das colunas contaria os valores, então nem o desenho aparece. */
  hidden?: boolean;
}) {
  const [active, setActive] = useState<number | null>(null);
  const markClass = series.find((s) => s.kind === "mark")?.colorClass ?? "bg-ink";
  if (columns.length === 0) return null;
  if (hidden) {
    return (
      <p className="bg-mist text-muted rounded-xl p-4 text-sm">
        Gráfico escondido junto com os valores. Toque no olho no topo (&quot;Mostrar valores&quot;)
        para ver.
      </p>
    );
  }

  const up = Math.max(
    0,
    ...columns.map((c) => (c.values[0] ?? 0) + (stacked ? (c.values[1] ?? 0) : 0)),
    ...(markers ?? []).map((m) => m ?? 0),
  );
  const down = diverging ? Math.max(0, ...columns.map((c) => c.values[1] ?? 0)) : 0;
  if (up === 0 && down === 0) {
    return <p className="text-muted py-6 text-center text-sm">Nada no período.</p>;
  }
  // Cada lado do eixo fica com pelo menos 20% da altura: valores pequenos continuam
  // visíveis e os rótulos do teto, do eixo e do piso não se sobrepõem (mesma escala).
  const raw = { top: up > 0 ? niceCeiling(up) : 0, bottom: down > 0 ? niceCeiling(down) : 0 };
  const top = Math.max(raw.top, raw.bottom / 4);
  const bottom = diverging && down > 0 ? Math.max(raw.bottom, top / 4) : 0;
  const span = top + bottom;
  const axis = (top / span) * 100; // % da altura acima do eixo
  const step = Math.ceil(columns.length / maxLabels);
  const current = active === null ? null : columns[active];

  return (
    <figure aria-label={ariaLabel} className="flex flex-col gap-3">
      {series.length > 1 && (
        <ul className="text-muted flex flex-wrap gap-x-4 gap-y-1 text-sm">
          {series.map((s) => (
            <li key={s.name} className="flex items-center gap-2">
              <span
                aria-hidden="true"
                className={
                  s.kind === "mark"
                    ? `h-0.5 w-3 ${s.colorClass}`
                    : `size-2.5 rounded-sm ${s.colorClass}`
                }
              />
              {s.name}
            </li>
          ))}
        </ul>
      )}
      {/* Com valores escritos, sobra espaço no alto: o da coluna mais alta não cobre a legenda. */}
      <div
        className={`relative ${heightClass} ${valueLabels?.some(Boolean) ? "mt-4" : ""}`}
        onMouseLeave={() => setActive(null)}
      >
        {/* Grade: teto, metade e eixo (e o piso, quando diverge). */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          <GridLine at={0} label={formatTick(top)} />
          <GridLine at={axis / 2} label={formatTick(top / 2)} />
          <GridLine at={axis} label={formatTick(0)} strong />
          {bottom > 0 && <GridLine at={100} label={formatTick(bottom)} />}
        </div>
        <ol
          className="absolute inset-0 grid pr-[4.5rem]"
          style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
        >
          {columns.map((column, index) => {
            const [first = 0, second = 0] = column.values;
            const highlighted = active === null || active === index;
            const marker = markers?.[index] ?? null;
            return (
              <li key={column.key} className="relative">
                <button
                  type="button"
                  aria-label={[
                    `${column.title}: ${column.texts.join(", ")}`,
                    ...extraNames.map((name, i) => `${name} ${column.extras?.[i] ?? "—"}`),
                  ].join(", ")}
                  onMouseEnter={() => setActive(index)}
                  onFocus={() => setActive(index)}
                  onBlur={() => setActive(null)}
                  className="focus-visible:outline-brand absolute inset-0 rounded-md focus-visible:outline-2"
                >
                  <span
                    className={`absolute left-1/2 w-[58%] ${barClass} -translate-x-1/2 transition-opacity ${stacked && second > 0 ? "" : "rounded-t-[4px]"} ${series[0]?.colorClass} ${highlighted ? "" : "opacity-40"}`}
                    style={{
                      bottom: `${100 - axis}%`,
                      height: first > 0 ? `max(2px, ${(first / span) * 100}%)` : 0,
                    }}
                  />
                  {stacked && second > 0 && (
                    <span
                      className={`absolute left-1/2 w-[58%] ${barClass} -translate-x-1/2 rounded-t-[4px] transition-opacity ${series[1]?.colorClass} ${highlighted ? "" : "opacity-40"}`}
                      style={{
                        // 2px de espaço sobre a primeira série (a ponta arredondada fica no topo).
                        bottom: `calc(${100 - axis + (first / span) * 100}% + ${first > 0 ? 2 : 0}px)`,
                        height: `max(2px, ${(second / span) * 100}%)`,
                      }}
                    />
                  )}
                  {valueLabels?.[index] && (
                    <span
                      aria-hidden="true"
                      className="text-ink bg-surface pointer-events-none absolute left-1/2 z-[1] -translate-x-1/2 rounded px-1 text-xs font-medium whitespace-nowrap tabular-nums max-sm:text-xs"
                      style={{
                        bottom: `calc(${100 - axis + (labelBase(first + (stacked ? second : 0), marker, span) / span) * 100}% + 6px)`,
                      }}
                    >
                      {valueLabels[index]}
                    </span>
                  )}
                  {marker !== null && marker > 0 && (
                    <span
                      className={`absolute left-1/2 h-0.5 w-[78%] max-w-9 -translate-x-1/2 ${markClass} ${highlighted ? "" : "opacity-40"}`}
                      style={{ bottom: `${100 - axis + (marker / span) * 100}%` }}
                    />
                  )}
                  {diverging && (
                    <span
                      className={`absolute left-1/2 w-[58%] ${barClass} -translate-x-1/2 rounded-b-[4px] transition-opacity ${series[1]?.colorClass} ${highlighted ? "" : "opacity-40"}`}
                      style={{
                        top: `${axis}%`,
                        height: second > 0 ? `max(2px, ${(second / span) * 100}%)` : 0,
                      }}
                    />
                  )}
                </button>
              </li>
            );
          })}
        </ol>
        {current && active !== null && (
          <div
            role="status"
            className="bg-ink text-bg pointer-events-none absolute -top-2 z-10 min-w-36 -translate-x-1/2 -translate-y-full rounded-lg px-3 py-2 text-xs shadow-lg"
            style={{
              left: `clamp(5rem, calc((100% - 4.5rem) * ${(active + 0.5) / columns.length}), calc(100% - 9rem))`,
            }}
          >
            <p className="font-semibold">{current.title}</p>
            {series.map((s, i) => (
              <p key={s.name} className="mt-0.5 flex items-center gap-2 tabular-nums">
                <span
                  aria-hidden="true"
                  className={
                    s.kind === "mark"
                      ? `h-0.5 w-2 ${s.colorClass}`
                      : `size-2 rounded-sm ${s.colorClass}`
                  }
                />
                <span className="opacity-80">{s.name}</span>
                <span className="ml-auto font-medium">{current.texts[i]}</span>
              </p>
            ))}
            {extraNames.map((name, i) => (
              <p key={name} className="mt-0.5 flex items-center gap-2 tabular-nums">
                <span aria-hidden="true" className="size-2" />
                <span className="opacity-80">{name}</span>
                <span className="ml-auto font-medium">{current.extras?.[i] ?? "—"}</span>
              </p>
            ))}
          </div>
        )}
      </div>
      <ol
        aria-hidden="true"
        className="text-muted grid pr-[4.5rem] text-xs"
        style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
      >
        {columns.map((column, index) => {
          const fromEnd = columns.length - 1 - index;
          // Em tela estreita, metade dos rótulos: seis meses não cabem lado a lado em 360 px.
          const narrow = fromEnd % (step * 2) === 0;
          return (
            <li
              key={column.key}
              className={`text-center whitespace-nowrap ${narrow ? "" : "max-sm:invisible"}`}
            >
              {fromEnd % step === 0 ? column.label : ""}
            </li>
          );
        })}
      </ol>
      {/* Tabela ignora width: 1px; o div sr-only a recorta (sem rolagem lateral em 360 px). */}
      <div className="sr-only">
        <table>
          <caption>{ariaLabel}</caption>
          <thead>
            <tr>
              <th scope="col">Mês</th>
              {series.map((s) => (
                <th key={s.name} scope="col">
                  {s.name}
                </th>
              ))}
              {extraNames.map((name) => (
                <th key={name} scope="col">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {columns.map((column) => (
              <tr key={column.key}>
                <th scope="row">{column.title}</th>
                {column.texts.map((text, i) => (
                  <td key={series[i]?.name ?? i}>{text}</td>
                ))}
                {extraNames.map((name, i) => (
                  <td key={name}>{column.extras?.[i] ?? "—"}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}

function GridLine({ at, label, strong = false }: { at: number; label: string; strong?: boolean }) {
  return (
    <div className="absolute inset-x-0" style={{ top: `${at}%` }}>
      <div
        className={`mr-[4.5rem] border-t ${strong ? "border-muted/50" : "border-line border-dashed"}`}
      />
      <span className="text-muted absolute right-0 w-[4.25rem] -translate-y-1/2 text-right text-xs tabular-nums">
        {label}
      </span>
    </div>
  );
}

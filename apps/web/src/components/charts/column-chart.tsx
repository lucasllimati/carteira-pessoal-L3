"use client";

import { useId, useState } from "react";

import {
  type ChartFooter,
  type ChartRow,
  fileSlug,
  footerValues,
  sheetColumns,
} from "@/lib/chart-table";
import { todayIso } from "@/lib/forms";
import { formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";

import { TableDownload } from "../table-download";
import { BTN_LINK } from "../ui";
import { ChartHead, changeFrom, columnHelp } from "./chart-help";
import { ChartLegend, useLegend } from "./chart-legend";
import {
  CHART_FIGURE,
  ChartTip,
  ChartTipStrip,
  type Tip,
  type TipRow,
  topParts,
} from "./chart-tip";

/**
 * Colunas por mês (skill dataviz): marcas finas com ponta arredondada de 4px ancoradas
 * na linha de base, grade discreta, dica no hover e no foco do teclado, legenda quando
 * há duas séries e uma tabela com os mesmos números, que se abre em "Ver em tabela" e que
 * o leitor de tela lê mesmo fechada. Com `diverging`, a segunda série
 * desce abaixo do eixo (ex.: compras para cima, vendas para baixo), na mesma escala.
 * Com `stacked`, as séries sobem uma em cima da outra (2px de espaço entre elas); com
 * `markers`, um traço horizontal por coluna marca uma referência (ex.: o orçamento do
 * mês), descrito pela série de `kind: "mark"`.
 * Com `signed` (pilha com ganho e perda), as partes positivas sobem e as negativas descem a
 * partir do eixo, e o traço marca a soma.
 * Tocar num nome da legenda esconde a série do desenho e da dica (a escala se ajusta); a
 * tabela continua com todos os números.
 * No alto contraste do sistema, as barras guardam a cor delas (sem isso, sumiam).
 * Os números chegam prontos para desenhar; os textos (já formatados, ou ocultos)
 * vêm de quem chama.
 */
/** O nome pode repetir (setor é texto da pessoa): a chave no React é a posição. */
export type ChartSeries = {
  name: string;
  colorClass: string;
  /** Cor CSS no lugar da classe (a cor de uma classe de ativo). */
  color?: string;
  kind?: "bar" | "mark";
};
export type ChartColumn = {
  key: string;
  label: string;
  title: string;
  values: number[];
  texts: string[];
  /** Linhas a mais da dica, na ordem de `extraNames` (não são desenhadas). */
  extras?: string[];
};

const CELL = "px-3 py-2";
const MAX_LABELS = 7;
// No celular a última coluna é estreita: centrado, o valor dela cairia em cima dos valores do eixo.
const LAST_LABEL = "max-sm:right-0 max-sm:left-auto max-sm:translate-x-0";
const sum = (values: number[]) => values.reduce((total, value) => total + value, 0);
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
  columns: given,
  series,
  ariaLabel,
  formatTick,
  diverging = false,
  stacked: piled = false,
  signed = false,
  markers: allMarkers,
  heightClass = "h-56",
  barClass = "max-w-7",
  maxLabels = MAX_LABELS,
  valueLabels: allLabels,
  extraNames = [],
  columnName = "Mês",
  compare = false,
  hidden = false,
  table = true,
  footer,
}: {
  columns: ChartColumn[];
  series: ChartSeries[];
  ariaLabel: string;
  formatTick: (value: number) => string;
  diverging?: boolean;
  stacked?: boolean;
  /** Pilha com partes negativas, que descem abaixo do eixo. */
  signed?: boolean;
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
  /** O que é cada coluna, no cabeçalho da tabela para leitor de tela. */
  columnName?: string;
  /** A dica diz quanto mudou contra a coluna anterior (séries no tempo, uma medida só). */
  compare?: boolean;
  /** "Ocultar valores": a altura das colunas contaria os valores, então nem o desenho aparece. */
  hidden?: boolean;
  /** "Ver em tabela" abaixo do gráfico. Desligue onde a tela já mostra os mesmos números. */
  table?: boolean;
  /** Total e média no fim da tabela, por coluna de números (séries e depois `extraNames`).
   * Só onde somar faz sentido: saldo e patrimônio não se somam. */
  footer?: ChartFooter<ChartColumn>;
}) {
  const stacked = piled || signed;
  const [active, setActive] = useState<number | null>(null);
  const [open, setOpen] = useState(false);
  const tableId = useId();
  const keys = series.map((s, i) => `${i}-${s.name}`);
  const legend = useLegend(keys);
  const shows = keys.map((key) => legend.isOn(key));
  const whole = shows.every(Boolean);
  const columns = whole
    ? given
    : given.map((c) => ({ ...c, values: c.values.map((v, i) => (shows[i] === false ? 0 : v)) }));
  const markers = series.some((s, i) => s.kind === "mark" && !shows[i]) ? undefined : allMarkers;
  // O valor escrito em cima é o da coluna inteira.
  const valueLabels = series.every((s, i) => s.kind === "mark" || shows[i]) ? allLabels : undefined;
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
    ...columns.map((c) => (stacked ? sum(c.values.filter((v) => v > 0)) : (c.values[0] ?? 0))),
    ...(markers ?? []).map((m) => m ?? 0),
  );
  const down = signed
    ? Math.max(0, ...columns.map((c) => -sum(c.values.filter((v) => v < 0))))
    : diverging
      ? Math.max(0, ...columns.map((c) => c.values[1] ?? 0))
      : 0;
  if (up === 0 && down === 0 && whole) {
    return <p className="text-muted py-6 text-center text-sm">Nada no período.</p>;
  }
  // Cada lado do eixo fica com pelo menos 20% da altura: valores pequenos continuam
  // visíveis e os rótulos do teto, do eixo e do piso não se sobrepõem (mesma escala).
  const raw = { top: up > 0 ? niceCeiling(up) : 0, bottom: down > 0 ? niceCeiling(down) : 0 };
  const top = Math.max(raw.top, raw.bottom / 4) || 1;
  const bottom = down > 0 ? Math.max(raw.bottom, top / 4) : 0;
  const span = top + bottom;
  const axis = (top / span) * 100; // % da altura acima do eixo
  const step = Math.ceil(columns.length / maxLabels);
  const current = active === null ? null : columns[active];
  const latest = given.findLastIndex((c) => c.values.some((value) => value !== 0));

  const focusable = active ?? Math.max(latest, 0);

  const sizeOf = (column: ChartColumn) => (stacked ? sum(column.values) : (column.values[0] ?? 0));
  const today = todayIso();
  const highest = given.reduce((best, c) => (sizeOf(c) > sizeOf(best) ? c : best));
  const drawn = given.filter((c) => sizeOf(c) !== 0).length;
  // Numa pilha, o total é a primeira linha a mais; sem ela, não há texto pronto para o total.
  const peakText = stacked && series.length > 1 ? highest.extras?.[0] : highest.texts[0];
  const help = columnHelp({
    columnName,
    series,
    diverging,
    stacked,
    signed,
    peak: drawn > 1 && peakText ? `${highest.title}: ${peakText}` : null,
  });

  // Meses que já passaram: o mais novo em cima, como nas outras tabelas. Previsão: em ordem.
  const last = columns[columns.length - 1].key;
  const past = /^\d{4}/.test(last) && last <= today;
  const rows = past ? columns.toReversed() : columns;

  const cellsOf = (column: ChartColumn): ChartRow => ({
    title: column.title,
    cells: [...column.texts, ...extraNames.map((_, i) => column.extras?.[i] ?? "—")],
  });
  const names = [...series.map((s) => s.name), ...extraNames];
  const averaged = columns.filter(footer?.counts ?? (() => true));
  const unit = footer?.unit ?? (columnName === "Ano" ? ["ano", "anos"] : ["mês", "meses"]);
  const dollars = columns.some((c) => c.texts.some((text) => text.includes("US$")));
  const footRows: ChartRow[] = [
    { title: "Total", values: footerValues(columns.map(cellsOf), footer?.total ?? [], false) },
    {
      title: `Média (${count(averaged.length, unit[0], unit[1])})`,
      values: footerValues(averaged.map(cellsOf), footer?.mean ?? [], true),
    },
  ]
    // Um período só: o total e a média repetiriam a linha.
    .filter((row) => columns.length > 1 && row.values.some((value) => value !== null))
    .map(({ title, values }) => ({
      title,
      cells: values.map((v) => (v === null ? "" : formatMoney(v, dollars ? "USD" : "BRL"))),
    }));

  const tipOf = (column: ChartColumn): Tip => {
    const parts = series.map((s, i) => ({
      name: s.name,
      value: column.texts[i],
      colorClass: s.color ? undefined : s.colorClass,
      color: s.color,
      line: s.kind === "mark",
      size: s.kind === "mark" ? (signed ? Infinity : 1) : Math.abs(column.values[i] ?? 0),
    }));
    const visible = parts.filter((_, i) => shows[i]);
    const { shown, rest } = stacked ? topParts(visible) : { shown: visible, rest: 0 };
    const extras = extraNames.map((name, i) => ({
      // Com uma parte escondida, a coluna fica menor que o total escrito.
      name: stacked && !whole && i === 0 ? `${name} (com tudo)` : name,
      value: column.extras?.[i] ?? "—",
    }));
    const rows: TipRow[] = shown.map(({ name, value, colorClass, color, line }) => ({
      name,
      value,
      colorClass,
      color,
      line,
    }));
    if (rest > 0) rows.push({ name: `e mais ${rest}`, value: "", colorClass: "", line: false });
    const index = columns.indexOf(column);
    const before = columns[index - 1];
    const change = compare
      ? changeFrom(
          before && { size: sizeOf(before) },
          { key: column.key, size: sizeOf(column) },
          today,
        )
      : null;
    if (change)
      extras.push({ name: `Contra o ${columnName.toLowerCase()} anterior`, value: change });
    // Pilha: o total vem primeiro, porque é a altura da coluna.
    return { title: column.title, rows: stacked ? [...extras, ...rows] : [...rows, ...extras] };
  };
  /** A coluna debaixo do ponteiro, em qualquer altura: no toque, o alvo é a faixa toda. */
  const fromPointer = (event: React.PointerEvent<HTMLElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    const at = Math.floor(((event.clientX - box.left) / box.width) * columns.length);
    setActive(Math.min(columns.length - 1, Math.max(0, at)));
  };
  /** Um Tab entra no gráfico; as setas andam pelas colunas. */
  const onKey = (event: React.KeyboardEvent<HTMLOListElement>) => {
    const from = active ?? focusable;
    const moves: Record<string, number> = {
      ArrowRight: from + 1,
      ArrowLeft: from - 1,
      Home: 0,
      End: columns.length - 1,
    };
    if (!(event.key in moves)) return;
    event.preventDefault();
    const to = Math.min(columns.length - 1, Math.max(0, moves[event.key]));
    event.currentTarget.querySelectorAll("button")[to]?.focus();
  };

  return (
    <figure aria-label={ariaLabel} className={CHART_FIGURE}>
      <ChartHead lines={help}>
        <ChartLegend
          legend={legend}
          items={series.map((s, i) => ({
            key: keys[i],
            name: s.name,
            mark: (
              <span
                aria-hidden="true"
                className={
                  s.kind === "mark"
                    ? `h-0.5 w-3 forced-color-adjust-none forced-colors:bg-[CanvasText] ${s.colorClass}`
                    : `size-2.5 rounded-sm forced-color-adjust-none ${s.color ? "" : s.colorClass}`
                }
                style={s.color ? { background: s.color } : undefined}
              />
            ),
          }))}
        />
      </ChartHead>
      {/* Com valores escritos, sobra espaço no alto: o da coluna mais alta não cobre a legenda. */}
      <div className={`relative ${heightClass} ${valueLabels?.some(Boolean) ? "mt-4" : ""}`}>
        {/* Grade: teto, metade e eixo (e o piso, quando diverge). */}
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          <GridLine at={0} label={formatTick(top)} />
          <GridLine at={axis / 2} label={formatTick(top / 2)} />
          <GridLine at={axis} label={formatTick(0)} strong />
          {bottom > 0 && <GridLine at={100} label={formatTick(signed ? -bottom : bottom)} />}
        </div>
        <ol
          className="absolute inset-y-0 right-[4.5rem] left-0 grid touch-pan-y"
          onPointerMove={fromPointer}
          onPointerDown={fromPointer}
          onPointerLeave={() => setActive(null)}
          onKeyDown={onKey}
          style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}
        >
          {columns.map((column, index) => {
            const [first = 0, second = 0] = column.values;
            const height = stacked ? sum(column.values) : first;
            // A ponta arredondada fica só na parte de cima da pilha.
            const last = stacked ? column.values.findLastIndex((value) => value > 0) : 0;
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
                  tabIndex={index === focusable ? 0 : -1}
                  onFocus={() => setActive(index)}
                  onBlur={() => setActive(null)}
                  className="focus-visible:outline-brand absolute inset-0 rounded-md forced-color-adjust-none focus-visible:outline-2"
                >
                  {signed && (
                    <SignedParts
                      column={column}
                      series={series}
                      axis={axis}
                      span={span}
                      className={`w-[58%] ${barClass} ${highlighted ? "" : "opacity-40"}`}
                    />
                  )}
                  <span
                    className={`absolute left-1/2 w-[58%] ${barClass} -translate-x-1/2 transition-opacity ${last > 0 ? "" : "rounded-t-[4px]"} ${series[0]?.colorClass} ${highlighted ? "" : "opacity-40"}`}
                    style={{
                      background: series[0]?.color,
                      bottom: `${100 - axis}%`,
                      height: first > 0 && !signed ? `max(2px, ${(first / span) * 100}%)` : 0,
                    }}
                  />
                  {stacked &&
                    !signed &&
                    column.values.slice(1).map((value, i) => {
                      if (value <= 0) return null;
                      const below = sum(column.values.slice(0, i + 1));
                      // Os 2px entre as partes saem da altura da parte, não da pilha: com
                      // várias, o topo continua no valor certo.
                      const gap = below > 0 ? 2 : 0;
                      return (
                        <span
                          key={i}
                          className={`absolute left-1/2 w-[58%] ${barClass} -translate-x-1/2 transition-opacity ${last === i + 1 ? "rounded-t-[4px]" : ""} ${series[i + 1]?.colorClass} ${highlighted ? "" : "opacity-40"}`}
                          style={{
                            background: series[i + 1]?.color,
                            bottom: `calc(${100 - axis + (below / span) * 100}% + ${gap}px)`,
                            height: `max(1px, calc(${(value / span) * 100}% - ${gap}px))`,
                          }}
                        />
                      );
                    })}
                  {valueLabels?.[index] && (
                    <span
                      aria-hidden="true"
                      className={`text-ink bg-surface pointer-events-none absolute left-1/2 z-[1] -translate-x-1/2 rounded px-1 text-xs font-medium whitespace-nowrap tabular-nums ${index === columns.length - 1 && columns.length > 6 ? LAST_LABEL : ""}`}
                      style={{
                        bottom: `calc(${100 - axis + (labelBase(height, marker, span) / span) * 100}% + 6px)`,
                      }}
                    >
                      {valueLabels[index]}
                    </span>
                  )}
                  {marker !== null && (signed || marker > 0) && (
                    <span
                      className={`absolute left-1/2 h-0.5 w-[78%] max-w-9 -translate-x-1/2 forced-colors:bg-[CanvasText] ${markClass} ${highlighted ? "" : "opacity-40"}`}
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
          <div className="pointer-events-none absolute inset-y-0 right-[4.5rem] left-0">
            <ChartTip
              tip={tipOf(current)}
              x={((active + 0.5) / columns.length) * 100}
              gap={50 / columns.length}
            />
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
      <ChartTipStrip tip={tipOf(current ?? columns[Math.max(latest, 0)])} />
      {table && (
        <button
          type="button"
          aria-expanded={open}
          aria-controls={tableId}
          onClick={() => setOpen(!open)}
          className={`${BTN_LINK} self-start print:hidden`}
        >
          {open ? "Fechar a tabela" : "Ver em tabela"}
        </button>
      )}
      {/* Fechada, a tabela fica só para o leitor de tela. Ela ignora width: 1px; o div sr-only
          a recorta (sem rolagem lateral em 360 px). */}
      <div
        id={tableId}
        {...(open && { role: "region", tabIndex: 0, "aria-label": `Tabela: ${ariaLabel}` })}
        className={
          open
            ? "border-line focus-visible:outline-brand relative max-h-96 overflow-auto rounded-xl border focus-visible:outline-2"
            : "sr-only"
        }
      >
        <table className="w-full text-sm tabular-nums">
          <caption className="sr-only">{ariaLabel}</caption>
          <thead className="bg-mist text-muted sticky top-0 z-[1] text-xs">
            <tr>
              <th scope="col" className={`${CELL} text-left`}>
                {columnName}
              </th>
              {names.map((name, i) => (
                <th key={i} scope="col" className={`${CELL} text-right`}>
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((column) => (
              <tr key={column.key} className="border-line border-t">
                <th scope="row" className={`${CELL} text-left font-medium whitespace-nowrap`}>
                  {column.title}
                </th>
                {cellsOf(column).cells.map((text, i) => (
                  <td key={i} className={`${CELL} text-right whitespace-nowrap`}>
                    {text}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
          {footRows.length > 0 && (
            <tfoot className="bg-mist sticky bottom-0 font-semibold">
              {footRows.map((row) => (
                <tr key={row.title} className="border-line border-t">
                  <th scope="row" className={`${CELL} text-left whitespace-nowrap`}>
                    {row.title}
                  </th>
                  {row.cells.map((text, i) => (
                    <td key={i} className={`${CELL} text-right whitespace-nowrap`}>
                      {text}
                    </td>
                  ))}
                </tr>
              ))}
            </tfoot>
          )}
        </table>
      </div>
      {open && (
        <div>
          <TableDownload
            screen={fileSlug(ariaLabel)}
            what={`a tabela: ${ariaLabel}`}
            columns={sheetColumns(columnName, names, rows.map(cellsOf))}
            rows={[...rows.map(cellsOf), ...footRows]}
            hidden={hidden}
          />
        </div>
      )}
    </figure>
  );
}

/** As partes de uma coluna com ganho e perda: as positivas sobem do eixo, as negativas descem. */
function SignedParts({
  column,
  series,
  axis,
  span,
  className,
}: {
  column: ChartColumn;
  series: ChartSeries[];
  axis: number;
  span: number;
  className: string;
}) {
  return column.values.map((value, i) => {
    if (value === 0) return null;
    const before = column.values.slice(0, i).filter((other) => other > 0 === value > 0);
    const from = Math.abs(sum(before));
    const gap = from > 0 ? 2 : 0;
    const edge = value > 0 ? "bottom" : "top";
    const base = (value > 0 ? 100 - axis : axis) + (from / span) * 100;
    return (
      <span
        key={i}
        className={`absolute left-1/2 -translate-x-1/2 rounded-[2px] transition-opacity ${series[i]?.color ? "" : series[i]?.colorClass} ${className}`}
        style={{
          [edge]: `calc(${base}% + ${gap}px)`,
          height: `max(1px, calc(${(Math.abs(value) / span) * 100}% - ${gap}px))`,
          background: series[i]?.color,
        }}
      />
    );
  });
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

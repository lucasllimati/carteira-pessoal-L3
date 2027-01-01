"use client";

import { useMemo, useRef, useState } from "react";

import { dayNumber, labelIndexes, nearestDay, pointAt } from "@/lib/analysis";
import { formatPercent } from "@/lib/format";
import { moneyScale } from "@/lib/money-scale";

import { ChartHead, investedHelp, valueHelp } from "./chart-help";
import { ChartLegend, useLegend } from "./chart-legend";
import { CHART_FIGURE, ChartTip, ChartTipStrip, type Tip } from "./chart-tip";

/**
 * Evolução de duas séries no mesmo eixo de dinheiro: valor de mercado (`--series-1`) e valor
 * aplicado (`--series-2`), com a faixa entre as duas pintada de leve (a diferença). O eixo
 * começa perto do menor valor (`moneyScale`) e, aí, uma nota avisa. Cresce com o cartão. Feito para séries longas (um
 * ponto por pregão, semanal na parte antiga): o eixo x é de **datas**, então anos com
 * pontos diários e semanais ocupam a mesma largura. Um único alvo interativo com papel
 * de slider: o ponteiro escolhe o dia mais próximo; ↑/→ avançam um ponto, ↓/← voltam,
 * PageUp/PageDown andam 30 dias, Home/End vão às pontas. Guia vertical com os dois
 * pontos, dica visual (o leitor de tela ouve o `aria-valuetext`) e uma tabela para
 * leitor de tela (um ponto por mês quando a série é longa). Números prontos para
 * desenhar e textos já formatados (ou ocultos) vêm de quem chama.
 */
export type ValueChartPoint = {
  /** Data AAAA-MM-DD (posição no eixo e agrupamento da tabela por mês). */
  key: string;
  label: string;
  title: string;
  market: number;
  invested: number;
  marketText: string;
  investedText: string;
  /** Lucro ou prejuízo do dia em dinheiro, com sinal; sem ele, a dica só tem o %. */
  gainText?: string;
  extraText?: string;
  /** Segunda linha extra da dica (ex.: a quantidade do ativo na data). */
  quantityText?: string;
};

// Cabem sem encostar em 360 px (rótulos como "set/26").
const MAX_LABELS = 4;
const PAGE_DAYS = 30;
const TABLE_DAILY_LIMIT = 60; // acima disso, a tabela resume um ponto por mês

export function ValueChart({
  points,
  ariaLabel,
  formatTick,
  extraName,
  quantityName,
  heightClass = "min-h-64 flex-1",
  names = { market: "Valor de mercado", invested: "Valor aplicado" },
  step = "dias",
  investedOnly = false,
}: {
  points: ValueChartPoint[];
  ariaLabel: string;
  formatTick: (value: number) => string;
  /** Nome da linha extra da dica (ex.: proventos acumulados). */
  extraName?: string;
  /** Nome da segunda linha extra (ex.: "Quantidade"). */
  quantityName?: string;
  heightClass?: string;
  /** Nomes das duas linhas (o simulador usa "Saldo projetado" e "Total aportado"). */
  names?: { market: string; invested: string };
  /** Unidade de cada ponto, para o slider ("dias" na evolução, "meses" no simulador). */
  step?: string;
  /** Sem valor de mercado (cotações desligadas): só a linha do aplicado, nunca duas iguais. */
  investedOnly?: boolean;
}) {
  const [active, setActive] = useState<number | null>(null);
  const area = useRef<HTMLDivElement>(null);
  const legend = useLegend(investedOnly ? ["invested"] : ["market", "invested"]);
  const showMarket = !investedOnly && legend.isOn("market");
  const showInvested = legend.isOn("invested");

  // Desenho e tabela dependem só dos pontos: não refaz a cada movimento do ponteiro.
  const drawing = useMemo(() => {
    const days = points.map((p) => dayNumber(p.key));
    const span = days.length > 1 ? days[days.length - 1] - days[0] : 0;
    const scale = moneyScale(
      points.flatMap((p) => [
        ...(showMarket ? [p.market] : []),
        ...(showInvested ? [p.invested] : []),
      ]),
    );
    const xs = days.map((day) => (span === 0 ? 50 : ((day - days[0]) / span) * 100));
    const y = (value: number) => 100 - ((value - scale.low) / (scale.high - scale.low)) * 100;
    const path = (pick: (p: ValueChartPoint) => number) =>
      points.map((p, i) => `${i === 0 ? "M" : "L"}${xs[i]},${y(pick(p))}`).join(" ");
    const market = path((p) => p.market);
    const last = points.length - 1;
    // Com as duas linhas, a faixa entre elas; só o mercado, a área até o zero, se ele aparece.
    const back = points
      .map((p, i) => `L${xs[i]},${y(p.invested)}`)
      .reverse()
      .join(" ");
    const base = scale.fromZero ? `L${xs[last]},100 L${xs[0]},100` : "";
    const edge = showInvested ? back : base;
    const rows =
      points.length > TABLE_DAILY_LIMIT
        ? points.filter((p, i) => i === last || points[i + 1].key.slice(0, 7) !== p.key.slice(0, 7))
        : points;
    return {
      days,
      xs,
      y,
      scale,
      market,
      invested: path((p) => p.invested),
      fill: points.length && edge ? `${market} ${edge} Z` : "",
      labels: labelIndexes(days, MAX_LABELS),
      rows,
    };
  }, [points, showMarket, showInvested]);

  if (points.length === 0) return null;

  const last = points.length - 1;
  const { days, xs, y, scale } = drawing;
  const withGain = !investedOnly && points.some((p) => p.gainText);
  const current = active === null ? null : points[active];
  const summary = (p: ValueChartPoint) =>
    investedOnly
      ? `${p.title}: ${names.invested} ${p.investedText}`
      : `${p.title}: ${names.market} ${p.marketText}, ${names.invested} ${p.investedText}`;

  const tipOf = (p: ValueChartPoint): Tip => {
    const gap = investedOnly ? null : gapText(p);
    return {
      title: p.title,
      rows: [
        ...(showMarket
          ? [{ name: names.market, value: p.marketText, colorClass: "bg-series-1" }]
          : []),
        ...(showInvested
          ? [{ name: names.invested, value: p.investedText, colorClass: "bg-series-2", line: true }]
          : []),
        ...(gap ? [{ name: "Diferença", value: gap }] : []),
        ...(gap && p.gainText ? [{ name: "Lucro ou prejuízo", value: p.gainText }] : []),
        ...(extraName && p.extraText ? [{ name: extraName, value: p.extraText }] : []),
        ...(quantityName && p.quantityText ? [{ name: quantityName, value: p.quantityText }] : []),
      ],
    };
  };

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
    <figure aria-label={ariaLabel} className={`${CHART_FIGURE} flex-1`}>
      <ChartHead lines={investedOnly ? investedHelp(names.invested) : valueHelp(names)}>
        <ChartLegend
          legend={legend}
          items={[
            ...(investedOnly
              ? []
              : [
                  {
                    key: "market",
                    name: names.market,
                    mark: <span className="bg-series-1 h-2.5 w-4 rounded-sm" />,
                  },
                ]),
            {
              key: "invested",
              name: names.invested,
              mark: <span className="bg-series-2 h-0.5 w-4 rounded-full" />,
            },
          ]}
        />
      </ChartHead>
      <div className={`relative ${heightClass}`}>
        <div aria-hidden="true" className="pointer-events-none absolute inset-0">
          {scale.ticks.map((tick) => (
            <div key={tick} className="absolute inset-x-0" style={{ top: `${y(tick)}%` }}>
              <div
                className={`mr-[4.5rem] border-t ${tick === scale.low ? "border-muted/50" : "border-line border-dashed"}`}
              />
              <span className="text-muted absolute right-0 w-[4.25rem] -translate-y-1/2 text-right text-xs tabular-nums">
                {formatTick(tick)}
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
            {showMarket && (
              <>
                <path d={drawing.fill} className="fill-series-1" opacity={0.15} />
                <path
                  d={drawing.market}
                  fill="none"
                  className="stroke-series-1"
                  strokeWidth={2}
                  strokeLinejoin="round"
                  vectorEffect="non-scaling-stroke"
                />
              </>
            )}
            {showInvested && (
              <path
                d={drawing.invested}
                fill="none"
                className="stroke-series-2"
                strokeWidth={2}
                strokeLinejoin="round"
                vectorEffect="non-scaling-stroke"
              />
            )}
            {points.length === 1 && (
              <>
                {showMarket && (
                  <circle cx={50} cy={y(points[0].market)} r={1.5} className="fill-series-1" />
                )}
                {showInvested && (
                  <circle cx={50} cy={y(points[0].invested)} r={1.5} className="fill-series-2" />
                )}
              </>
            )}
          </svg>
          {current && active !== null && (
            <>
              <div
                aria-hidden="true"
                className="border-muted/60 pointer-events-none absolute inset-y-0 border-l"
                style={{ left: `${xs[active]}%` }}
              />
              {[
                ...(showMarket ? [{ value: current.market, tone: "bg-series-1" }] : []),
                ...(showInvested ? [{ value: current.invested, tone: "bg-series-2" }] : []),
              ].map(({ value, tone }) => (
                <span
                  key={tone}
                  aria-hidden="true"
                  className={`${tone} ring-surface pointer-events-none absolute size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full ring-2`}
                  style={{ left: `${xs[active]}%`, top: `${y(value)}%` }}
                />
              ))}
            </>
          )}
          {/* Um alvo só, mesmo com mil pontos: o ponteiro escolhe a data mais próxima. */}
          <div
            ref={area}
            role="slider"
            tabIndex={0}
            aria-label={`${ariaLabel}. Use as setas para andar pelos ${step}.`}
            aria-valuemin={0}
            aria-valuemax={last}
            aria-valuenow={active ?? last}
            aria-valuetext={summary(points[active ?? last])}
            onPointerMove={(event) => fromPointer(event.clientX)}
            onPointerDown={(event) => fromPointer(event.clientX)}
            onPointerLeave={() => {
              // Com o foco do teclado aqui, o ponto escolhido fica (o leitor de tela o lê).
              if (document.activeElement !== area.current) setActive(null);
            }}
            onFocus={() => setActive((value) => value ?? last)}
            onBlur={() => setActive(null)}
            onKeyDown={onKey}
            className="focus-visible:outline-brand absolute inset-0 cursor-crosshair touch-pan-y rounded-md focus-visible:outline-2"
          />
          {current && active !== null && <ChartTip tip={tipOf(current)} x={xs[active]} />}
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
      {!scale.fromZero && (
        <p className="text-muted text-xs">A escala não começa no zero, para a variação aparecer.</p>
      )}
      <ChartTipStrip tip={tipOf(current ?? points[last])} />
      {/* Tabela ignora width: 1px; o div sr-only a recorta (sem rolagem lateral em 360 px). */}
      <div className="sr-only">
        <table>
          <caption>
            {ariaLabel}
            {drawing.rows.length !== points.length
              ? " (um ponto por mês; o gráfico tem todos os pregões)"
              : ""}
          </caption>
          <thead>
            <tr>
              <th scope="col">Data</th>
              {!investedOnly && <th scope="col">{names.market}</th>}
              <th scope="col">{names.invested}</th>
              {withGain && <th scope="col">Lucro ou prejuízo</th>}
              {extraName && <th scope="col">{extraName}</th>}
              {quantityName && <th scope="col">{quantityName}</th>}
            </tr>
          </thead>
          <tbody>
            {drawing.rows.map((point) => (
              <tr key={point.key}>
                <th scope="row">{point.title}</th>
                {!investedOnly && <td>{point.marketText}</td>}
                <td>{point.investedText}</td>
                {withGain && <td>{point.gainText ?? ""}</td>}
                {extraName && <td>{point.extraText ?? ""}</td>}
                {quantityName && <td>{point.quantityText ?? ""}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </figure>
  );
}

/** Quanto a primeira linha está acima ou abaixo da segunda; nada com os valores ocultos. */
function gapText(p: ValueChartPoint): string | null {
  if (p.invested <= 0 || p.marketText.includes("•")) return null;
  return formatPercent(((p.market / p.invested - 1) * 100).toFixed(2));
}

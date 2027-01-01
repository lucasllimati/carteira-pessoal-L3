"use client";

import Link from "next/link";
import { useMemo, useState } from "react";

import { assetHref } from "@/components/asset-link";
import { ChevronRightIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { NotAdvice } from "@/components/not-advice";
import { Segmented } from "@/components/segmented";
import { StaleQuoteNote } from "@/components/stale-quotes";
import { BTN_LINK, CARD, CHIP } from "@/components/ui";
import type { Resource } from "@/components/use-resource";
import type { Opportunity, Situation } from "@/lib/analysis";
import { inSituation, opportunities } from "@/lib/analysis";
import type { Limits } from "@/lib/concentration";
import type { AssetPriceRanges, Position, PriceRanges, WatchItem } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative, toChartNumber } from "@/lib/format";
import {
  PERIODS,
  periodName,
  rangeSentence,
  trackLayout,
  unavailableText,
  versusAverage,
  windowOf,
  type Period,
} from "@/lib/price-range";

import { PeriodChart } from "./period-chart";
import { PriceRangeDetails } from "./price-range-details";
import { PriceRangeLegend, PriceRangeTrack } from "./price-range-track";
import { Tags } from "./tags";

/** Escala das barras: ±40% do preço médio ocupam metade da trilha (passou disso, cheia). */
const SCALE_PCT = 40;

const SITUATIONS: { value: Situation; label: string }[] = [
  { value: "all", label: "Todos" },
  { value: "below_average", label: "Abaixo do que paguei" },
  { value: "below_ceiling", label: "Abaixo do teto" },
  { value: "above_ceiling", label: "Acima do teto" },
];

type RangeStatus = "loading" | "error" | "ready";

/**
 * Cotação de hoje × preço médio (barra divergente a partir do PM) e × preço teto, da
 * carteira e da lista de acompanhamento. Abaixo do teto vem primeiro, do mais folgado ao
 * mais apertado, uma linha por ativo que abre com o detalhe; o preço médio é o que a pessoa pagou e não ordena nem ganha cor. Quem já
 * passou do limite por ativo traz o aviso de concentração. Com as cotações
 * ligadas, cada ativo traz também a gráfico e a faixa de preço do período (30 dias a 12 meses;
 * média, mínima e máxima dos fechamentos), escolhida num só lugar para a lista toda. A
 * faixa chega à parte: a lista aparece logo e a faixa entra quando a API responde.
 */
export function OpportunitiesCard({
  positions,
  watch,
  currency,
  hidden,
  quotes,
  limits,
  ranges,
  period,
  onPeriod,
}: {
  positions: Position[];
  watch: WatchItem[];
  /** `null` = as duas moedas; cada linha mostra a sua. */
  currency: CurrencyCode | null;
  hidden: boolean;
  quotes: boolean;
  limits: Limits;
  /** A faixa e o gráfico de 12 meses, que a aba busca uma vez (`usePriceRanges`). */
  ranges: { state: Resource<PriceRanges>; reload: () => Promise<void> };
  /** O mesmo período vale para a lista de acompanhamento, na mesma aba. */
  period: Period;
  onPeriod: (period: Period) => void;
}) {
  const rows = opportunities(
    positions,
    watch.filter((item) => currency === null || item.currency === currency),
    limits,
  );
  const [situation, setSituation] = useState<Situation>("all");
  const shown = inSituation(rows, situation);
  const current = ranges.state.kind === "ready" ? ranges.state.data : null;
  const status: RangeStatus = ranges.state.kind;
  const byTicker = useMemo(
    () => new Map<string, AssetPriceRanges>(current?.items.map((i) => [i.ticker, i])),
    [current],
  );

  return (
    <section aria-labelledby="oportunidades" className={CARD}>
      <div>
        <h2 id="oportunidades" className="font-display text-lg font-semibold">
          Oportunidades: preço × preço médio e teto
        </h2>
        <p className="text-muted text-sm">
          Primeiro, quem está abaixo do seu preço teto, do mais folgado ao mais apertado. Toque num
          ativo para ver a faixa de preço e a barra contra o que você pagou (seu preço médio): ela
          não diz se o preço está bom.
        </p>
      </div>
      {!quotes ? (
        <p className="text-muted text-sm">Ligue as cotações para comparar com o preço de hoje.</p>
      ) : rows.length === 0 ? (
        <p className="text-muted text-sm">Nenhum ativo com cotação agora.</p>
      ) : (
        <>
          <div role="group" aria-label="Situação do preço" className="flex flex-wrap gap-2">
            {SITUATIONS.map(({ value, label }) => (
              <button
                key={value}
                type="button"
                aria-pressed={situation === value}
                onClick={() => setSituation(value)}
                className={CHIP}
              >
                {label} <span className="font-normal">{inSituation(rows, value).length}</span>
              </button>
            ))}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Segmented
              label="Período do gráfico, da média e da faixa de preço"
              value={String(period)}
              onChange={(next) => onPeriod(Number(next) as Period)}
              options={PERIODS.map((days) => ({ value: String(days), label: periodName(days) }))}
            />
            {status === "loading" && (
              <p role="status" className="text-muted text-xs">
                Carregando a faixa de preço…
              </p>
            )}
          </div>
          {ranges.state.kind === "error" && (
            <LoadError
              message={`Não deu para carregar a faixa de preço. ${ranges.state.message}`}
              onRetry={ranges.reload}
            />
          )}
          {shown.length === 0 ? (
            <p className="text-muted text-sm">Nenhum ativo nesta situação agora.</p>
          ) : (
            <ul className="divide-line -my-1 flex flex-col divide-y" aria-label="Oportunidades">
              {shown.map((row) => (
                <OpportunityRow
                  key={`${row.source}-${row.ticker}`}
                  row={row}
                  hidden={hidden}
                  period={period}
                  status={status}
                  item={byTicker.get(row.ticker)}
                />
              ))}
            </ul>
          )}
          {status === "ready" && <PriceRangeLegend />}
          <NotAdvice />
        </>
      )}
    </section>
  );
}

function OpportunityRow({
  row,
  hidden,
  period,
  status,
  item,
}: {
  row: Opportunity;
  hidden: boolean;
  period: Period;
  status: RangeStatus;
  item: AssetPriceRanges | undefined;
}) {
  const money = (value: string) => formatMoney(value, row.currency, hidden);
  const levels = [
    row.averageCost !== null && `PM ${money(row.averageCost)}`,
    row.ceilingPrice !== null && `Teto ${money(row.ceilingPrice)}`,
  ].filter(Boolean);
  return (
    <li>
      <details className="group/linha">
        <summary className="focus-visible:outline-brand flex cursor-pointer list-none items-center gap-2 rounded-lg py-2.5 before:hidden! focus-visible:outline-2">
          <span className="flex min-w-0 flex-1 flex-col gap-1">
            <span className="flex flex-wrap items-baseline gap-x-2">
              <span className="font-semibold">{row.ticker}</span>
              {row.source === "acompanhamento" && (
                <span className="text-muted text-xs">
                  acompanhando{row.priority !== null && ` · nota ${row.priority}`}
                </span>
              )}
            </span>
            <Tags tags={row.tags} />
            {row.overLimit && (
              <span className="text-warn-ink text-xs font-medium">
                ⚠ Já passou do seu limite por ativo: comprar mais concentra a carteira.
              </span>
            )}
          </span>
          {/* No celular a linha do preço vai para o detalhe: aqui não cabe. */}
          <span className="hidden shrink-0 sm:block [&>span]:flex-col [&>span]:items-end [&>span]:gap-0.5">
            <PeriodChart item={item} period={period} />
          </span>
          <span className="flex shrink-0 flex-col items-end text-sm tabular-nums">
            <span className="font-semibold">{money(row.price)}</span>
            {row.ceilingGap !== null && (
              <span className="text-muted text-xs">
                {isNegative(row.ceilingGap)
                  ? `${formatPercent(row.ceilingGap.replace("-", "")).replace("+", "")} acima do teto`
                  : `${formatPercent(row.ceilingGap).replace("+", "")} abaixo do teto`}
              </span>
            )}
          </span>
          <ChevronRightIcon className="text-muted size-4 shrink-0 transition-transform group-open/linha:rotate-90 motion-reduce:transition-none" />
        </summary>
        <div className="flex flex-col gap-2 pb-4">
          <div className="sm:hidden">
            <PeriodChart item={item} period={period} />
          </div>
          {row.vsAverage !== null && <AverageBar pct={row.vsAverage} />}
          {levels.length > 0 && (
            <p className="text-muted text-xs tabular-nums">{levels.join(" · ")}</p>
          )}
          <RangeBlock row={row} period={period} status={status} item={item} hidden={hidden} />
          <AssetPageLink ticker={row.ticker} />
        </div>
      </details>
      <StaleQuoteNote quotedOn={row.quotedOn} />
    </li>
  );
}

const AssetPageLink = ({ ticker }: { ticker: string }) => (
  <Link href={assetHref(ticker)} className={BTN_LINK}>
    Abrir tudo de {ticker}
  </Link>
);

/** A faixa de preço do período escolhido: trilha, frase com os números e o detalhe. */
export function RangeBlock({
  row,
  period,
  status,
  item,
  hidden,
}: {
  row: Opportunity;
  period: Period;
  status: RangeStatus;
  item: AssetPriceRanges | undefined;
  hidden: boolean;
}) {
  if (status === "error") return null;
  if (status === "loading") {
    return <span aria-hidden="true" className="bg-mist block h-6 animate-pulse rounded-full" />;
  }
  if (!item) {
    return <p className="text-muted text-xs">Sem fechamentos guardados deste ativo.</p>;
  }
  const money = (value: string) => formatMoney(value, row.currency, hidden);
  const window = windowOf(item, period);
  const sentence = window ? rangeSentence(window, money) : null;
  const versus = window ? versusAverage(row.price, window) : null;
  const filled =
    window !== null && window.average !== null && window.low !== null && window.high !== null;
  return (
    <div className="flex flex-col gap-1.5">
      {window && filled && sentence ? (
        <>
          <PriceRangeTrack
            layout={trackLayout({
              price: row.price,
              low: window.low ?? row.price,
              high: window.high ?? row.price,
              average: window.average ?? row.price,
              cost: row.averageCost,
              ceiling: row.ceilingPrice,
            })}
          />
          <p className="text-xs">{sentence}</p>
          {versus && <p className="text-muted text-xs">Cotação de hoje {versus}.</p>}
        </>
      ) : (
        <p className="text-muted text-xs">
          {window?.unavailable
            ? unavailableText(window.unavailable, window.days)
            : `Sem faixa para os últimos ${periodName(period)}.`}
        </p>
      )}
      <PriceRangeDetails item={item} currency={row.currency} hidden={hidden} ticker={row.ticker} />
    </div>
  );
}

/** Barra divergente a partir do preço médio (o centro): esquerda abaixo, direita acima. */
function AverageBar({ pct }: { pct: string }) {
  const value = toChartNumber(pct);
  const width = Math.min(Math.abs(value) / SCALE_PCT, 1) * 50;
  const below = value < 0;
  return (
    <div className="flex items-center gap-3">
      <span
        aria-hidden="true"
        className="bg-mist relative block h-2 flex-1 overflow-hidden rounded-full"
      >
        <span className="bg-muted/60 absolute inset-y-0 left-1/2 w-px" />
        <span
          className="bg-muted/60 absolute inset-y-0 rounded-full"
          style={below ? { right: "50%", width: `${width}%` } : { left: "50%", width: `${width}%` }}
        />
      </span>
      <span className="w-36 shrink-0 text-right text-xs whitespace-nowrap tabular-nums">
        {below
          ? `${formatPercent(pct.replace("-", "")).replace("+", "")} abaixo do PM`
          : `${formatPercent(pct).replace("+", "")} acima do PM`}
      </span>
    </div>
  );
}

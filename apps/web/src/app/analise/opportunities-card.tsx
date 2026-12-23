"use client";

import { useCallback, useMemo, useState } from "react";

import { LoadError } from "@/components/load-error";
import { NotAdvice } from "@/components/not-advice";
import { StaleQuoteNote } from "@/components/stale-quotes";
import { CARD } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import type { Opportunity } from "@/lib/analysis";
import { opportunities } from "@/lib/analysis";
import type { Limits } from "@/lib/concentration";
import * as api from "@/lib/api";
import type { AssetPriceRanges, Position, PriceRanges, WatchItem } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative, toChartNumber } from "@/lib/format";
import {
  DEFAULT_PERIOD,
  PERIODS,
  rangeSentence,
  trackLayout,
  unavailableText,
  versusAverage,
  windowOf,
  type Period,
} from "@/lib/price-range";
import { whenFree } from "@/lib/when-free";

import { PriceRangeDetails } from "./price-range-details";
import { PriceRangeLegend, PriceRangeTrack } from "./price-range-track";
import { Tags } from "./tags";

/** Escala das barras: ±40% do preço médio ocupam metade da trilha (passou disso, cheia). */
const SCALE_PCT = 40;

const CHIP =
  "border-line hover:border-muted focus-visible:outline-brand aria-pressed:bg-accent aria-pressed:text-on-accent aria-pressed:border-accent min-h-9 rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2";

type RangeStatus = "loading" | "error" | "ready";

/**
 * Cotação de hoje × preço médio (barra divergente a partir do PM) e × preço teto, da
 * carteira e da lista de acompanhamento. Abaixo do teto vem primeiro, do mais folgado ao
 * mais apertado; o preço médio é o que a pessoa pagou e não ordena nem ganha cor. Quem já
 * passou do limite por ativo traz o aviso de concentração. Com as cotações
 * ligadas, cada ativo traz também a faixa de preço dos últimos 30, 60, 90 ou 120 dias
 * (média, mínima e máxima dos fechamentos), escolhida num só lugar para a lista toda. A
 * faixa chega à parte: a lista aparece logo e a faixa entra quando a API responde.
 */
export function OpportunitiesCard({
  positions,
  watch,
  currency,
  hidden,
  quotes,
  limits,
}: {
  positions: Position[];
  watch: WatchItem[];
  currency: CurrencyCode;
  hidden: boolean;
  quotes: boolean;
  limits: Limits;
}) {
  const [period, setPeriod] = useState<Period>(DEFAULT_PERIOD);
  const rows = opportunities(
    positions,
    watch.filter((item) => item.currency === currency),
    limits,
  );
  const load = useCallback(
    (): Promise<PriceRanges> =>
      quotes
        ? whenFree(() => api.getPriceRanges(currency, true))
        : Promise.resolve({ currency, quotes_requested: false, items: [] }),
    [currency, quotes],
  );
  const ranges = useResource(load);
  // O `useResource` guarda a resposta anterior até a nova chegar: trocar de moeda ou ligar as
  // cotações não pode mostrar a faixa (ou a falta dela) de antes.
  const current = ranges.state.kind === "ready" ? ranges.state.data : null;
  const fresh =
    current !== null && current.currency === currency && current.quotes_requested === quotes;
  const status: RangeStatus = ranges.state.kind === "error" ? "error" : fresh ? "ready" : "loading";
  const byTicker = useMemo(
    () => new Map<string, AssetPriceRanges>(fresh ? current.items.map((i) => [i.ticker, i]) : []),
    [fresh, current],
  );

  return (
    <section aria-labelledby="oportunidades" className={CARD}>
      <div>
        <h2 id="oportunidades" className="font-display text-lg font-semibold">
          Oportunidades: preço × preço médio e teto
        </h2>
        <p className="text-muted text-sm">
          Primeiro, quem está abaixo do seu preço teto, do mais folgado ao mais apertado. A barra
          mostra a cotação contra o que você pagou (seu preço médio): ela não diz se o preço está
          bom.
        </p>
      </div>
      {!quotes ? (
        <p className="text-muted text-sm">Ligue as cotações para comparar com o preço de hoje.</p>
      ) : rows.length === 0 ? (
        <p className="text-muted text-sm">Nenhum ativo com cotação agora.</p>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <div
              role="group"
              aria-label="Período da média e da faixa de preço"
              className="flex flex-wrap items-center gap-2"
            >
              <span className="text-muted text-sm">Período</span>
              {PERIODS.map((days) => (
                <button
                  key={days}
                  type="button"
                  aria-pressed={period === days}
                  onClick={() => setPeriod(days)}
                  className={CHIP}
                >
                  {days} dias
                </button>
              ))}
            </div>
            {status === "ready" && <PriceRangeLegend />}
            {status === "loading" && (
              <p role="status" className="text-muted text-xs">
                Carregando a faixa de preço…
              </p>
            )}
            {ranges.state.kind === "error" && (
              <LoadError
                message={`Não deu para carregar a faixa de preço. ${ranges.state.message}`}
                onRetry={ranges.reload}
              />
            )}
          </div>
          <ul className="divide-line flex flex-col divide-y" aria-label="Oportunidades">
            {rows.map((row) => (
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
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="flex items-baseline gap-2">
          <span className="font-semibold">{row.ticker}</span>
          {row.source === "acompanhamento" && (
            <span className="text-muted text-xs">acompanhando</span>
          )}
        </span>
        <span className="text-sm tabular-nums">{money(row.price)}</span>
      </div>
      <StaleQuoteNote quotedOn={row.quotedOn} />
      {row.vsAverage !== null && <AverageBar pct={row.vsAverage} />}
      {levels.length > 0 && <p className="text-muted text-xs tabular-nums">{levels.join(" · ")}</p>}
      <RangeBlock row={row} period={period} status={status} item={item} hidden={hidden} />
      {row.overLimit && (
        <p className="text-warn-ink text-xs font-medium">
          ⚠ Já passou do seu limite por ativo: comprar mais concentra a carteira.
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <Tags tags={row.tags} />
        {row.ceilingGap !== null && (
          <span className="text-muted tabular-nums">
            {isNegative(row.ceilingGap)
              ? `${formatPercent(row.ceilingGap.replace("-", "")).replace("+", "")} acima do teto`
              : `${formatPercent(row.ceilingGap).replace("+", "")} abaixo do teto`}
          </span>
        )}
      </div>
    </li>
  );
}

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
            : `Sem faixa para os últimos ${period} dias.`}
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

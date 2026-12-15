"use client";

import type { Opportunity } from "@/lib/analysis";
import { opportunities } from "@/lib/analysis";
import type { Position, WatchItem } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative, toChartNumber } from "@/lib/format";

import { StaleQuoteNote } from "@/components/stale-quotes";

import { Tags } from "./tags";

/** Escala das barras: ±40% do preço médio ocupam metade da trilha (passou disso, cheia). */
const SCALE_PCT = 40;

/**
 * Cotação de hoje × preço médio (barra divergente a partir do PM) e × preço teto, da
 * carteira e da lista de acompanhamento. Abaixo do teto vem primeiro.
 */
export function OpportunitiesCard({
  positions,
  watch,
  currency,
  hidden,
  quotes,
}: {
  positions: Position[];
  watch: WatchItem[];
  currency: CurrencyCode;
  hidden: boolean;
  quotes: boolean;
}) {
  const rows = opportunities(
    positions,
    watch.filter((item) => item.currency === currency),
  );
  return (
    <section
      aria-labelledby="oportunidades"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id="oportunidades" className="font-display text-lg font-semibold">
          Oportunidades: preço × preço médio e teto
        </h2>
        <p className="text-muted text-sm">
          Barra para a esquerda: cotação abaixo do seu preço médio. Primeiro, quem está abaixo do
          seu preço teto.
        </p>
      </div>
      {!quotes ? (
        <p className="text-muted text-sm">Ligue as cotações para comparar com o preço de hoje.</p>
      ) : rows.length === 0 ? (
        <p className="text-muted text-sm">Nenhum ativo com cotação agora.</p>
      ) : (
        <ul className="divide-line flex flex-col divide-y" aria-label="Oportunidades">
          {rows.map((row) => (
            <OpportunityRow key={`${row.source}-${row.ticker}`} row={row} hidden={hidden} />
          ))}
        </ul>
      )}
    </section>
  );
}

function OpportunityRow({ row, hidden }: { row: Opportunity; hidden: boolean }) {
  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="flex items-baseline gap-2">
          <span className="font-semibold">{row.ticker}</span>
          {row.source === "acompanhamento" && (
            <span className="text-muted text-xs">acompanhando</span>
          )}
        </span>
        <span className="text-sm tabular-nums">{formatMoney(row.price, row.currency, hidden)}</span>
      </div>
      <StaleQuoteNote quotedOn={row.quotedOn} />
      {row.vsAverage !== null && <AverageBar pct={row.vsAverage} />}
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
          className={`absolute inset-y-0 rounded-full ${below ? "bg-series-1" : "bg-series-2"}`}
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

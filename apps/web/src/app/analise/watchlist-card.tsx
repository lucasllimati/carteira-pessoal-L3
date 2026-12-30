"use client";

import { useState } from "react";

import { SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { StaleQuoteNote } from "@/components/stale-quotes";
import type { Resource } from "@/components/use-resource";
import { WatchModal } from "@/components/watch-form";
import { useWatchReports } from "@/components/use-watch-reports";
import * as api from "@/lib/api";
import type { AssetPriceRanges, WatchItem } from "@/lib/api";
import { formatPriceToBook } from "@/lib/fund-report";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatPercent, isNegative } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { Pulse } from "@/components/card";
import { belowBook, multiplesText } from "@/lib/watch-multiples";
import { BTN_SECONDARY, CARD } from "@/components/ui";

import type { Period } from "@/lib/price-range";

import { PeriodChart } from "./period-chart";

const ROW_ACTION =
  "focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full px-2 text-xs font-semibold focus-visible:outline-2 sm:min-h-8";

/**
 * Lista de acompanhamento: ativos que você ainda não tem (ou quer vigiar), com preço
 * teto opcional e uma nota. Com as cotações ligadas, mostra o preço e a distância até
 * o teto; os mesmos ativos entram em Oportunidades.
 */
export function WatchlistCard({
  state,
  reload,
  currency,
  hidden,
  prices,
  period,
}: {
  state: Resource<{ quotes_requested: boolean; items: WatchItem[] }>;
  reload: () => Promise<void>;
  /** `null` = "Tudo": a pessoa escolhe a moeda de cada ativo novo. */
  currency: CurrencyCode | null;
  hidden: boolean;
  period: Period;
  /** O gráfico de cada ativo; vazio enquanto não chega ou sem cotações. */
  prices: readonly AssetPriceRanges[];
}) {
  const items = state.kind === "ready" ? state.data.items : [];
  const [editing, setEditing] = useState<WatchItem | "new" | null>(null);
  const reports = useWatchReports(items);
  return (
    <section aria-labelledby="acompanhar" className={`${CARD} scroll-mt-24`}>
      <div>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 id="acompanhar" className="font-display text-lg font-semibold">
            Acompanhar
          </h2>
          <button type="button" onClick={() => setEditing("new")} className={BTN_SECONDARY}>
            Acompanhar um ativo
          </button>
        </div>
        <p className="text-muted text-sm">
          Ativos para comprar no futuro ou ver se compensam. Com preço teto, eles aparecem em
          Oportunidades quando ficam abaixo dele. Com P/VP máximo, você recebe um aviso na Visão
          geral.
        </p>
      </div>
      <WatchModal
        open={editing !== null}
        currency={currency}
        editing={editing === "new" ? null : editing}
        onClose={() => setEditing(null)}
        onSaved={reload}
      />
      {state.kind === "loading" && (
        <Pulse label="Carregando a lista de observação…" className="bg-mist h-16 rounded-xl" />
      )}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" && items.length === 0 && (
        <p className="text-muted text-sm">Nenhum ativo na lista ainda.</p>
      )}
      {items.length > 0 && (
        <ul className="divide-line flex flex-col divide-y" aria-label="Ativos acompanhados">
          {items.map((item) => (
            <WatchRow
              key={item.ticker}
              item={item}
              price={prices.find((p) => p.ticker === item.ticker)}
              period={period}
              multiples={
                reports.state.kind === "ready" ? multiplesText(item, reports.state.data) : null
              }
              cheap={
                reports.state.kind === "ready" && belowBook(item, reports.state.data, todayIso())
              }
              hidden={hidden}
              onEdit={() => setEditing(item)}
              onRemoved={reload}
            />
          ))}
        </ul>
      )}
      {reports.state.kind === "error" && reports.asked && (
        <p role="status" className="text-muted text-xs">
          O P/L e o P/VP não carregaram agora. O resto da lista está completo.
        </p>
      )}
    </section>
  );
}

function WatchRow({
  item,
  price,
  period,
  multiples,
  cheap,
  hidden,
  onEdit,
  onRemoved,
}: {
  item: WatchItem;
  price: AssetPriceRanges | undefined;
  period: Period;
  /** P/L e P/VP; `null` enquanto carrega ou sem número confiável. */
  multiples: string | null;
  /** No P/VP máximo que a pessoa definiu, ou abaixo. */
  cheap: boolean;
  hidden: boolean;
  onEdit: () => void;
  onRemoved: () => Promise<void>;
}) {
  const [error, setError] = useState<string | null>(null);
  async function remove() {
    setError(null);
    try {
      await api.removeWatchItem(item.ticker);
      await onRemoved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não foi possível remover.");
    }
  }
  return (
    <li className="flex flex-col gap-1 py-3 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <span className="flex items-baseline gap-2">
          <span className="font-semibold">{item.ticker}</span>
          {item.note && <span className="text-muted">{item.note}</span>}
        </span>
        <span className="flex items-baseline gap-3 tabular-nums">
          {item.market_price !== null && (
            <span>
              {formatMoney(item.market_price, item.currency, hidden)}
              {item.day_change_pct !== null && (
                <span className="ml-2 text-xs">
                  <SignedPercent value={item.day_change_pct} suffix="hoje" />
                </span>
              )}
            </span>
          )}
          <button
            type="button"
            onClick={onEdit}
            aria-label={`Editar ${item.ticker} da lista`}
            className={`${ROW_ACTION} text-brand`}
          >
            Editar
          </button>
          <button
            type="button"
            onClick={() => void remove()}
            aria-label={`Remover ${item.ticker} da lista`}
            className={`${ROW_ACTION} text-muted hover:text-loss`}
          >
            Remover
          </button>
        </span>
      </div>
      <p className="text-muted text-xs tabular-nums">
        {item.ceiling_price === null
          ? "Sem preço teto"
          : `Teto ${formatMoney(item.ceiling_price, item.currency, hidden)}`}
        {item.ceiling_gap_pct !== null &&
          (isNegative(item.ceiling_gap_pct)
            ? ` · ${formatPercent(item.ceiling_gap_pct.replace("-", "")).replace("+", "")} acima do teto`
            : ` · ${formatPercent(item.ceiling_gap_pct).replace("+", "")} abaixo do teto`)}
      </p>
      {(multiples || item.max_price_to_book !== null) && (
        <p className="text-muted flex flex-wrap items-center gap-x-2 text-xs tabular-nums">
          {multiples && <span>{multiples}</span>}
          {item.max_price_to_book !== null && (
            <span>P/VP máximo {formatPriceToBook(Number(item.max_price_to_book))}</span>
          )}
          {cheap && (
            <span className="bg-brand/10 text-brand rounded-full px-2 py-0.5 font-semibold">
              no seu P/VP
            </span>
          )}
        </p>
      )}
      <PeriodChart item={price} period={period} />
      <StaleQuoteNote quotedOn={item.quote_as_of} />
      {error && (
        <p role="alert" className="text-loss text-xs">
          {error}
        </p>
      )}
    </li>
  );
}

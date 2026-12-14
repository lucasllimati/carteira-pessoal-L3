"use client";

import { QuotesInvite } from "@/components/quotes-invite";
import { SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { changeSuffix, formatIndicator } from "@/lib/market";

/**
 * Faixa do mercado no topo da visão geral: dólar, euro, Ibovespa, S&P 500, Dow Jones,
 * Nasdaq, petróleo, ouro e bitcoin. A lista é fixa no servidor (nenhum dado seu sai) e
 * só é buscada com as cotações ligadas.
 */
export function MarketTape() {
  const { quotes } = usePortfolio();
  if (!quotes) {
    return (
      <section
        aria-label="Mercado hoje"
        className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl px-5 py-3 text-sm"
      >
        <QuotesInvite reason="Ligue as cotações para ver dólar, Ibovespa, S&P 500, petróleo e outros indicadores do dia." />
      </section>
    );
  }
  return <LiveTape />;
}

function LiveTape() {
  const { state, reload } = useResource(api.getMarketIndicators);
  if (state.kind === "loading") {
    return (
      <div
        role="status"
        aria-busy="true"
        aria-label="Carregando o mercado"
        className="bg-surface h-[4.5rem] animate-pulse rounded-2xl"
      />
    );
  }
  if (state.kind === "error") {
    return <LoadError message={state.message} onRetry={reload} className="bg-surface" />;
  }
  const now = new Date();
  return (
    // tabIndex: a faixa rola na horizontal no celular e precisa rolar pelo teclado também.
    <section
      aria-label="Mercado hoje"
      tabIndex={0}
      className="bg-surface focus-visible:outline-brand overflow-x-auto rounded-2xl focus-visible:outline-2"
    >
      <ul className="divide-line flex min-w-max divide-x">
        {state.data.items.map((item) => (
          <li key={item.key} className="flex min-w-[8.5rem] flex-1 flex-col gap-0.5 px-4 py-3">
            <span className="text-muted text-xs">{item.label}</span>
            <span className="text-sm font-semibold whitespace-nowrap tabular-nums">
              {formatIndicator(item)}
            </span>
            <span className="text-xs whitespace-nowrap">
              {item.day_change_pct === null ? (
                <span className="text-muted">sem variação</span>
              ) : (
                <SignedPercent value={item.day_change_pct} suffix={changeSuffix(item.as_of, now)} />
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

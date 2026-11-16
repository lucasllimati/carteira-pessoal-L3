"use client";

import Link from "next/link";
import { useState } from "react";

import { AllocationList } from "@/components/allocation-list";
import { CurrencySwitch } from "@/components/currency-switch";
import { EmptyPortfolio, SignedMoney, SignedPercent } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import type { CurrencySummary, Position } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";

export function Overview() {
  const { data, hidden, status, offline } = usePortfolio();
  const [chosen, setChosen] = useState<CurrencyCode | null>(null);

  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? (
      <OverviewSkeleton label={status.message} />
    ) : (
      <EmptyPortfolio />
    );
  }
  if (data.positions.length === 0 && data.realized.length === 0) return <EmptyPortfolio />;

  const currencies = data.summary.map((s) => s.currency);
  const currency = chosen && currencies.includes(chosen) ? chosen : currencies[0];
  const summary = data.summary.find((s) => s.currency === currency);
  if (!summary) return <EmptyPortfolio />;
  const positions = data.positions.filter((p) => p.currency === currency);

  return (
    <div className="flex flex-col gap-6">
      <Hero
        summary={summary}
        currencies={currencies}
        onCurrency={setChosen}
        hidden={hidden}
        hasMarket={data.quotes_requested && summary.market_value !== null}
      />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <section aria-labelledby="onde-esta" className="bg-surface rounded-2xl p-5 sm:p-6">
          <div className="mb-5 flex items-baseline justify-between gap-4">
            <h2 id="onde-esta" className="font-display text-lg font-semibold">
              Onde está o dinheiro
            </h2>
            <Link
              href="/carteira"
              className="text-brand text-sm font-medium underline-offset-4 hover:underline"
            >
              Ver posições
            </Link>
          </div>
          <AllocationList positions={positions} currency={currency} hidden={hidden} />
        </section>
        <TodayCard positions={positions} currency={currency} />
      </div>
    </div>
  );
}

function Hero({
  summary,
  currencies,
  onCurrency,
  hidden,
  hasMarket,
}: {
  summary: CurrencySummary;
  currencies: CurrencyCode[];
  onCurrency: (currency: CurrencyCode) => void;
  hidden: boolean;
  hasMarket: boolean;
}) {
  const { currency } = summary;
  return (
    <section
      aria-labelledby="patrimonio"
      className="bg-panel text-on-panel rounded-[28px] px-6 pt-6 pb-7 sm:px-9 sm:pt-8 sm:pb-9"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id="patrimonio" className="text-on-panel-muted font-medium">
          Patrimônio estimado
        </h1>
        <CurrencySwitch options={currencies} value={currency} onChange={onCurrency} />
      </div>
      <p className="font-display mt-4 text-[clamp(2.6rem,8vw,4.5rem)] leading-none font-semibold">
        {formatMoney(summary.current_value, currency, hidden)}
      </p>
      <p className="text-on-panel-muted mt-4 text-sm">
        {hasMarket && summary.unrealized_profit !== null ? (
          <>
            <SignedMoney
              amount={summary.unrealized_profit}
              currency={currency}
              hidden={hidden}
              onPanel
            />{" "}
            em relação ao que você pagou
            {summary.positions_without_quote > 0 &&
              `; ${summary.positions_without_quote} ativo(s) sem cotação entram pelo custo`}
          </>
        ) : (
          "Valor a preço de custo, sem cotação do dia."
        )}
      </p>
      <dl className="border-panel-line mt-8 grid grid-cols-2 gap-6 border-t pt-5 sm:max-w-lg">
        <div className="flex flex-col gap-1">
          <dt className="text-on-panel-muted text-sm">Custo da carteira</dt>
          <dd className="text-lg font-semibold tabular-nums">
            {formatMoney(summary.total_cost, currency, hidden)}
          </dd>
        </div>
        <div className="flex flex-col gap-1">
          <dt className="text-on-panel-muted text-sm">Lucro nas vendas</dt>
          <dd className="text-lg">
            <SignedMoney
              amount={summary.realized_profit}
              currency={currency}
              hidden={hidden}
              onPanel
            />
          </dd>
        </div>
      </dl>
    </section>
  );
}

/** Maiores variações do dia; sem cotações, explica o que ligar e o que sai do computador. */
function TodayCard({ positions, currency }: { positions: Position[]; currency: CurrencyCode }) {
  const { quotes, setQuotes, status } = usePortfolio();
  const movers = positions
    .filter((p) => p.day_change_pct !== null)
    .sort((a, b) => Math.abs(Number(b.day_change_pct)) - Math.abs(Number(a.day_change_pct)))
    .slice(0, 5);

  return (
    <section aria-labelledby="hoje" className="bg-surface rounded-2xl p-5 sm:p-6">
      <h2 id="hoje" className="font-display mb-4 text-lg font-semibold">
        Hoje no mercado
      </h2>
      {!quotes ? (
        <div className="flex flex-col items-start gap-3">
          <p className="text-muted text-sm">
            Ligue as cotações para ver valor de mercado, resultado e a variação do dia. Só os
            códigos dos ativos vão para o Yahoo Finance; quantidades e valores ficam aqui.
          </p>
          <button
            type="button"
            onClick={() => setQuotes(true)}
            disabled={status.kind === "loading"}
            className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-4 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
          >
            {status.kind === "loading" ? "Buscando cotações…" : "Buscar cotações"}
          </button>
        </div>
      ) : movers.length === 0 ? (
        <p className="text-muted text-sm">Sem variação disponível para estes ativos agora.</p>
      ) : (
        <ul className="divide-line -my-2.5 divide-y">
          {movers.map((p) => (
            <li key={p.ticker} className="flex items-center gap-3 py-2.5 text-sm">
              <span className="flex-1 font-semibold">{p.ticker}</span>
              <span className="text-muted tabular-nums">
                {p.market_price && formatMoney(p.market_price, currency)}
              </span>
              <span className="w-16 text-right font-medium">
                <SignedPercent value={p.day_change_pct ?? "0"} />
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function OverviewSkeleton({ label }: { label: string }) {
  return (
    <div className="flex flex-col gap-6" aria-busy="true">
      <p className="sr-only" role="status">
        {label}
      </p>
      <div className="bg-panel/80 h-64 animate-pulse rounded-[28px]" />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <div className="bg-surface h-72 animate-pulse rounded-2xl" />
        <div className="bg-surface h-72 animate-pulse rounded-2xl" />
      </div>
    </div>
  );
}

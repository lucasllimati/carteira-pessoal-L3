"use client";

import Link from "next/link";
import { useCallback, useState } from "react";

import { DarfAlertCard } from "@/components/darf-attention";
import { AllocationList } from "@/components/allocation-list";
import {
  AlertsCard,
  TopOpportunitiesCard,
  TopRecommendationsCard,
} from "@/components/dashboard-cards";
import { ColumnChart } from "@/components/charts/column-chart";
import { CurrencySwitch } from "@/components/currency-switch";
import { EmptyPortfolio, SignedMoney, SignedPercent } from "@/components/finance";
import { MonthNumbers } from "@/components/finance-month";
import { BudgetIcon, ReserveIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { MarketTape } from "@/components/market-tape";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { StaleBalances } from "@/components/stale-balances";
import { useResource } from "@/components/use-resource";
import { EvolutionCard } from "@/components/value-evolution-card";
import { portfolioAlerts } from "@/lib/alerts";
import * as api from "@/lib/api";
import type { ClassSlice, CurrencySummary, Position, ReserveOverview } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { progressPercent } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import type { CurrencyCode } from "@/lib/format";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  toChartNumber,
} from "@/lib/format";

export function Overview() {
  const { data, hidden, status, offline, quotes } = usePortfolio();
  const [chosen, setChosen] = useState<CurrencyCode | null>(null);
  const loadWatch = useCallback(() => api.getWatchlist(quotes), [quotes]);
  const watch = useResource(loadWatch);

  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? (
      <OverviewSkeleton label={status.message} />
    ) : (
      <EmptyPortfolio />
    );
  }
  const currencies = data.summary.map((s) => s.currency);
  const currency = chosen && currencies.includes(chosen) ? chosen : currencies[0];
  const summary = data.summary.find((s) => s.currency === currency);
  if (!summary) {
    // Nada no patrimônio; se já houver reserva, ela aparece embaixo do convite.
    const hasReserve = data.holdings.some((h) => h.is_emergency_reserve);
    return (
      <div className="flex flex-col gap-6">
        <EmptyPortfolio />
        {hasReserve && <ReserveCard currency="BRL" hidden={hidden} />}
        <FinanceCard hidden={hidden} />
      </div>
    );
  }
  const positions = data.positions.filter((p) => p.currency === currency);
  const classes = data.classes.filter((c) => c.currency === currency);
  const watchItems = watch.state.kind === "ready" ? watch.state.data.items : [];

  return (
    <div className="flex flex-col gap-6">
      <DarfAlertCard />
      {/* Sem cotações, o convite fica só no "Hoje no mercado" (antes aparecia três vezes). */}
      {quotes && <MarketTape />}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <Hero
            summary={summary}
            currencies={currencies}
            onCurrency={setChosen}
            hidden={hidden}
            hasMarket={data.quotes_requested && summary.market_value !== null}
          />
        </div>
        <div className="flex flex-col gap-6 xl:col-span-4">
          <TodayCard positions={positions} currency={currency} />
          <ReserveCard currency={currency} hidden={hidden} />
        </div>
      </div>
      <StaleBalances holdings={data.holdings} />
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <EvolutionCard currency={currency} assetClass={null} hidden={hidden} quotes={quotes} />
        </div>
        <div className="flex flex-col gap-6 xl:col-span-4">
          <WhereCard positions={positions} classes={classes} currency={currency} hidden={hidden} />
          <FinanceCard hidden={hidden} />
        </div>
      </div>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2 xl:grid-cols-3">
        <TopOpportunitiesCard
          positions={positions}
          watch={watchItems}
          currency={currency}
          hidden={hidden}
          quotes={quotes}
        />
        <TopRecommendationsCard positions={positions} hidden={hidden} />
        <AlertsCard
          alerts={portfolioAlerts({
            positions: data.positions,
            classes: data.classes,
            watch: watchItems,
            tickerTargets: data.ticker_targets,
            currency,
          })}
        />
      </div>
      <IncomeCard currency={currency} hidden={hidden} />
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
  const hasHoldings = summary.holdings_value !== "0.00";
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
        {formatMoney(summary.net_worth, currency, hidden)}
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
            {summary.total_return !== null &&
              summary.total_return !== summary.unrealized_profit && (
                <>
                  {"; com proventos, "}
                  <SignedMoney
                    amount={summary.total_return}
                    currency={currency}
                    hidden={hidden}
                    onPanel
                  />
                  {summary.total_return_pct !== null &&
                    !hidden &&
                    ` (${formatPercent(summary.total_return_pct)})`}
                </>
              )}
            {summary.positions_without_quote > 0 &&
              `; ${summary.positions_without_quote} ativo(s) sem cotação entram pelo custo`}
          </>
        ) : (
          "Na bolsa, valor a preço de custo, sem cotação do dia."
        )}
        {hasHoldings && " A reserva de emergência fica fora deste total."}
      </p>
      <dl
        className={`border-panel-line mt-8 grid grid-cols-2 gap-6 border-t pt-5 ${hasHoldings ? "sm:max-w-3xl sm:grid-cols-4" : "sm:max-w-lg"}`}
      >
        {hasHoldings && (
          <>
            <div className="flex flex-col gap-1">
              <dt className="text-on-panel-muted text-sm">Na bolsa</dt>
              <dd className="text-lg font-semibold tabular-nums">
                {formatMoney(summary.current_value, currency, hidden)}
              </dd>
            </div>
            <div className="flex flex-col gap-1">
              <dt className="text-on-panel-muted text-sm">Renda fixa e outros</dt>
              <dd className="text-lg font-semibold tabular-nums">
                {formatMoney(summary.holdings_value, currency, hidden)}
              </dd>
            </div>
          </>
        )}
        <div className="flex flex-col gap-1">
          <dt className="text-on-panel-muted text-sm">
            {hasHoldings ? "Custo na bolsa" : "Custo da carteira"}
          </dt>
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

/** Onde está o dinheiro: por classe (com meta, se houver) ou por ativo. */
function WhereCard({
  positions,
  classes,
  currency,
  hidden,
}: {
  positions: Position[];
  classes: ClassSlice[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [view, setView] = useState<"classes" | "assets">("classes");
  const held = classes.filter((c) => c.positions > 0);
  return (
    <section aria-labelledby="onde-esta" className="bg-surface @container rounded-2xl p-5 sm:p-6">
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
        <h2 id="onde-esta" className="font-display text-lg font-semibold">
          Onde está o dinheiro
        </h2>
        <div
          role="group"
          aria-label="Agrupar por"
          className="bg-mist inline-flex rounded-full p-1 text-sm font-medium"
        >
          {(
            [
              ["classes", "Por classe"],
              ["assets", "Por ativo"],
            ] as const
          ).map(([value, label]) => (
            <button
              key={value}
              type="button"
              aria-pressed={view === value}
              onClick={() => setView(value)}
              className={`rounded-full px-3 py-1.5 ${view === value ? "bg-surface text-ink shadow-sm" : "text-muted hover:text-ink"}`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>
      {view === "assets" ? (
        <AllocationList positions={positions} currency={currency} hidden={hidden} />
      ) : (
        <ol className="flex flex-col gap-3.5">
          {[...held]
            .sort((a, b) => toChartNumber(b.weight_pct) - toChartNumber(a.weight_pct))
            .map((slice) => {
              const max = Math.max(...held.map((c) => toChartNumber(c.weight_pct)), 1);
              return (
                <li
                  key={slice.asset_class}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 @lg:grid-cols-[7rem_minmax(0,1fr)_4.5rem_7.5rem]"
                >
                  <span className="truncate text-sm font-semibold">
                    {CLASS_LABEL[slice.asset_class]}
                  </span>
                  <span className="text-right text-sm tabular-nums @lg:order-last">
                    {formatMoney(slice.current_value, currency, hidden)}
                  </span>
                  <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                    <span
                      className="bg-chart block h-full rounded-full"
                      style={{
                        width: `${Math.max((toChartNumber(slice.weight_pct) / max) * 100, 1.5)}%`,
                      }}
                    />
                  </span>
                  <span className="text-muted text-right text-sm tabular-nums">
                    {formatPercent(slice.weight_pct).replace("+", "")}
                  </span>
                </li>
              );
            })}
        </ol>
      )}
      <Link
        href="/carteira"
        className="text-brand mt-5 inline-block text-sm font-medium underline-offset-4 hover:underline"
      >
        Ver posições e metas
      </Link>
    </section>
  );
}

/** Maiores variações do dia; sem cotações, explica o que ligar e o que sai do computador. */
function TodayCard({ positions, currency }: { positions: Position[]; currency: CurrencyCode }) {
  const { quotes, setQuotes, status, hidden } = usePortfolio();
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
            Ligue as cotações para ver valor de mercado, resultado, a variação do dia e indicadores
            como dólar e Ibovespa. Só os códigos dos ativos vão para o Yahoo Finance; quantidades e
            valores ficam aqui.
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
                {p.market_price && formatMoney(p.market_price, currency, hidden)}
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

function IncomeCard({ currency, hidden }: { currency: CurrencyCode; hidden: boolean }) {
  const { state, reload } = useResource(api.getIncome);
  const summary =
    state.kind === "ready" ? state.data.summary.find((s) => s.currency === currency) : undefined;
  const months =
    state.kind === "ready"
      ? state.data.months.filter((m) => m.currency === currency).slice(-12)
      : [];

  return (
    <section
      aria-labelledby="proventos-resumo"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="proventos-resumo" className="font-display text-lg font-semibold">
          Proventos
        </h2>
        <Link
          href="/proventos"
          className="text-brand text-sm font-medium underline-offset-4 hover:underline"
        >
          Ver tudo
        </Link>
      </div>
      {state.kind === "loading" && <div className="bg-mist h-36 animate-pulse rounded-xl" />}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" && !summary && (
        <p className="text-muted text-sm">
          Nenhum provento ainda. Importe o Excel de Movimentação da B3 ou registre à mão em
          Proventos.
        </p>
      )}
      {summary && (
        <>
          <dl className="grid grid-cols-2 gap-4">
            <div>
              <dt className="text-muted text-sm">Últimos 12 meses</dt>
              <dd className="font-display text-2xl font-semibold tabular-nums">
                {formatMoney(summary.last_12_months, currency, hidden)}
              </dd>
            </div>
            <div>
              <dt className="text-muted text-sm">Média por mês</dt>
              <dd className="font-display text-2xl font-semibold tabular-nums">
                {formatMoney(summary.monthly_average, currency, hidden)}
              </dd>
            </div>
          </dl>
          <ColumnChart
            heightClass="h-28"
            ariaLabel="Proventos dos últimos 12 meses"
            series={[{ name: "Recebido", colorClass: "bg-series-1" }]}
            formatTick={(value) => formatCompactMoney(value, currency, hidden)}
            columns={months.map((m) => ({
              key: m.month,
              label: formatMonth(m.month),
              title: formatMonthLong(m.month),
              values: [toChartNumber(m.amount)],
              texts: [formatMoney(m.amount, currency, hidden)],
            }))}
          />
        </>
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
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <div className="bg-surface h-72 animate-pulse rounded-2xl" />
        <div className="bg-surface h-72 animate-pulse rounded-2xl" />
      </div>
    </div>
  );
}

/** Reserva de emergência na visão geral: valor, último rendimento e meta. */
/**
 * Finanças do mês (por pessoa, não pela carteira): quanto há nas contas e o que sobrou.
 * Sem conta cadastrada, não aparece (o menu já leva a Finanças); erro também não
 * derruba a Visão geral.
 */
function FinanceCard({ hidden }: { hidden: boolean }) {
  const load = useCallback(() => api.getFinanceSummary(currentMonth()), []);
  const summary = useResource(load);
  if (summary.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-36 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando Finanças do mês…</span>
      </div>
    );
  }
  if (summary.state.kind === "error") return null;
  const data = summary.state.data;
  if (!data.accounts.some((a) => !a.archived)) return null;
  return (
    <section
      aria-labelledby="financas-card"
      className="bg-surface flex flex-col gap-3 rounded-2xl p-5"
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id="financas-card" className="flex items-center gap-2 font-semibold">
          <BudgetIcon className="text-brand size-5" />
          Finanças do mês
        </h2>
        <Link
          href="/financas"
          className="text-brand text-sm font-medium underline-offset-4 hover:underline"
        >
          Abrir Finanças
        </Link>
      </div>
      <MonthNumbers summary={data} hidden={hidden} compact />
    </section>
  );
}

function ReserveCard({ currency, hidden }: { currency: CurrencyCode; hidden: boolean }) {
  const reserve = useResource(api.getReserve);
  if (reserve.state.kind === "loading") {
    return <div className="bg-surface h-36 animate-pulse rounded-2xl" />;
  }
  if (reserve.state.kind === "error") {
    return <LoadError message={reserve.state.message} onRetry={reserve.reload} />;
  }
  const overview: ReserveOverview | undefined =
    reserve.state.data.find((o) => o.currency === currency) ?? reserve.state.data[0];
  return (
    <section
      aria-labelledby="reserva-card"
      className="bg-surface flex flex-col gap-3 rounded-2xl p-5"
    >
      <div className="flex items-center justify-between gap-3">
        <h2 id="reserva-card" className="flex items-center gap-2 font-semibold">
          <ReserveIcon className="text-brand size-5" />
          Reserva de emergência
        </h2>
        <Link
          href="/reserva"
          className="text-brand text-sm font-medium underline-offset-4 hover:underline"
        >
          {overview ? "Ver reserva" : "Criar"}
        </Link>
      </div>
      {overview ? (
        <>
          <p className="font-display text-2xl font-semibold tabular-nums">
            {formatMoney(overview.current_value, overview.currency, hidden)}
          </p>
          {overview.last_known && (
            <p className="text-muted text-sm">
              <SignedMoney
                amount={overview.last_known.amount}
                currency={overview.currency}
                hidden={hidden}
              />{" "}
              em {formatMonthLong(overview.last_known.month)}
            </p>
          )}
          {overview.goal && (
            <div
              role="progressbar"
              aria-label="Quanto da meta da reserva já foi guardado"
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={
                hidden ? undefined : progressPercent(overview.current_value, overview.goal.target)
              }
              aria-valuetext={hidden ? "oculto" : undefined}
              className="bg-mist h-2 overflow-hidden rounded-full"
            >
              {/* Com os valores ocultos, a proporção da meta também fica oculta. */}
              {!hidden && (
                <span
                  className="bg-accent block h-full rounded-full"
                  style={{
                    width: `${progressPercent(overview.current_value, overview.goal.target)}%`,
                  }}
                />
              )}
            </div>
          )}
        </>
      ) : (
        <p className="text-muted text-sm">
          Separe o dinheiro de imprevistos: fica fora do patrimônio e você acompanha quanto rende.
        </p>
      )}
    </section>
  );
}

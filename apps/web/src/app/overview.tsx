"use client";

import { TermHint } from "@/components/term-hint";
import Link from "next/link";
import { useCallback, useState } from "react";

import { DarfAlertCard } from "@/components/darf-attention";
import { AllocationList } from "@/components/allocation-list";
import {
  AlertsCard,
  TopOpportunitiesCard,
  TopRecommendationsCard,
} from "@/components/dashboard-cards";
import { Glossary } from "@/components/glossary";
import { ColumnChart } from "@/components/charts/column-chart";
import { CurrencySwitch } from "@/components/currency-switch";
import { EmptyPortfolio, InvestInvite, SignedMoney, SignedPercent } from "@/components/finance";
import { GoalMilestones } from "@/components/goal-milestones";
import { MonthNumbers } from "@/components/finance-month";
import { BudgetIcon, ReserveIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { MarketTape } from "@/components/market-tape";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { StaleBalances } from "@/components/stale-balances";
import { StaleQuotes } from "@/components/stale-quotes";
import { NetWorthCard } from "@/components/net-worth-card";
import { NetWorthHistoryCard } from "@/components/net-worth-history-card";
import { useResource, type Resource } from "@/components/use-resource";
import { EvolutionCard } from "@/components/value-evolution-card";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { BackupNotice } from "@/components/backup-notice";
import { SharedNotice } from "@/components/shared-notice";
import { AssumptionsReview } from "@/components/assumptions-review";
import { NextDaysCard } from "./next-days-card";
import { ReturnsSnapshot } from "./returns-snapshot";
import { ThisMonthCard } from "./this-month-card";
import { portfolioAlerts } from "@/lib/alerts";
import * as api from "@/lib/api";
import type { ClassSlice, CurrencySummary, Position, ReserveOverview } from "@/lib/api";
import { CLASS_LABEL } from "@/lib/classes";
import { progressPercent, subtractMoney, sumMoney } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import { todayIso } from "@/lib/forms";
import { monthsLabel, realSpending, reserveMonths } from "@/lib/insights";
import { rollingAverages } from "@/lib/chart-stats";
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
  const { data, hidden, status, offline, quotes, activePortfolio, activePortfolioId } =
    usePortfolio();
  const [chosen, setChosen] = useState<CurrencyCode | null>(null);
  const loadWatch = useCallback(() => api.getWatchlist(quotes), [quotes]);
  const watch = useResource(loadWatch);
  // Carregados uma vez e repartidos: reserva, Finanças e proventos alimentam mais de um
  // cartão (o do patrimônio líquido usa os três).
  const reserve = useResource(api.getReserve);
  const loadFinance = useCallback(() => api.getFinanceSummary(currentMonth()), []);
  const finance = useResource(loadFinance);
  const income = useResource(api.getIncome);
  const limits = useConcentrationLimits();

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
    // Quem só usa Finanças também vê o patrimônio líquido e as metas (na principal).
    const onlyFinance =
      (activePortfolio ? activePortfolio.is_main : activePortfolioId === null) &&
      finance.state.kind === "ready" &&
      reserve.state.kind !== "loading" &&
      income.state.kind !== "loading" &&
      finance.state.data.accounts.some((a) => !a.archived);
    return (
      <div className="flex flex-col gap-6">
        {/* Quem só usa Finanças vê primeiro os próprios números; o convite vai para o fim.
            Enquanto Finanças carrega, nada no topo (o convite grande piscaria). */}
        {onlyFinance || finance.state.kind === "loading" ? (
          <h1 className="sr-only">Visão geral</h1>
        ) : (
          <EmptyPortfolio />
        )}
        {onlyFinance && finance.state.kind === "ready" && (
          <NetWorthCard
            investments="0.00"
            reserve={{
              data:
                reserve.state.kind === "ready"
                  ? (reserve.state.data.find((o) => o.currency === "BRL") ?? null)
                  : null,
              failed: reserve.state.kind === "error",
            }}
            finance={{ data: finance.state.data, failed: false }}
            income={{
              data:
                income.state.kind === "ready"
                  ? (income.state.data.summary.find((s) => s.currency === "BRL") ?? null)
                  : null,
              failed: income.state.kind === "error",
            }}
            foreignReserve={
              reserve.state.kind === "ready"
                ? reserve.state.data.find((o) => o.currency === "USD")?.current_value
                : undefined
            }
            onRetry={() => {
              void Promise.all([reserve.reload(), finance.reload(), income.reload()]);
            }}
            hidden={hidden}
          />
        )}
        {onlyFinance && <NetWorthHistoryCard hidden={hidden} />}
        {hasReserve && (
          <ReserveCard currency="BRL" hidden={hidden} reserve={reserve} finance={finance} />
        )}
        <FinanceCard hidden={hidden} finance={finance} />
        {onlyFinance && <InvestInvite />}
      </div>
    );
  }
  const positions = data.positions.filter((p) => p.currency === currency);
  const classes = data.classes.filter((c) => c.currency === currency);
  const watchItems = watch.state.kind === "ready" ? watch.state.data.items : [];
  const reserveBrl =
    reserve.state.kind === "ready"
      ? (reserve.state.data.find((o) => o.currency === "BRL") ?? null)
      : null;
  const financeData = finance.state.kind === "ready" ? finance.state.data : null;
  const hasAccounts = financeData?.accounts.some((a) => !a.archived) ?? false;
  // Só a carteira principal é patrimônio real (ADR 0009); sem reserva nem contas, o
  // patrimônio líquido repetiria o painel verde.
  // Sem a lista de carteiras ainda, só vale como principal se nenhuma outra foi escolhida.
  const isMain = activePortfolio ? activePortfolio.is_main : activePortfolioId === null;
  const showNetWorth =
    reserve.state.kind !== "loading" &&
    finance.state.kind !== "loading" &&
    income.state.kind !== "loading" &&
    (reserveBrl !== null ||
      hasAccounts ||
      data.summary.some((s) => s.currency !== "BRL") ||
      reserve.state.kind === "error" ||
      finance.state.kind === "error");

  const netWorthOnTop = showNetWorth && isMain;
  const netWorth = (
    <NetWorthCard
      investments={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
      reserve={{ data: reserveBrl, failed: reserve.state.kind === "error" }}
      finance={{ data: financeData, failed: finance.state.kind === "error" }}
      income={{
        data:
          income.state.kind === "ready"
            ? (income.state.data.summary.find((s) => s.currency === "BRL") ?? null)
            : null,
        failed: income.state.kind === "error",
      }}
      foreignInvestments={data.summary.find((s) => s.currency === "USD")?.net_worth}
      foreignReserve={
        reserve.state.kind === "ready"
          ? reserve.state.data.find((o) => o.currency === "USD")?.current_value
          : undefined
      }
      onRetry={() => {
        void Promise.all([reserve.reload(), finance.reload(), income.reload()]);
      }}
      hidden={hidden}
    />
  );
  const hasDollars = data.summary.some((s) => s.currency === "USD");

  // Ordem (revisão geral, item 7): primeiro o retrato da vida inteira (patrimônio líquido,
  // quanto rendeu, os próximos 7 dias e o mês em Finanças), depois os avisos recolhidos
  // e só então o detalhe dos investimentos. DARF vencido fica fora do recolhido.
  return (
    <div className="flex flex-col gap-6">
      <DarfAlertCard />
      {netWorthOnTop && (
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
          <div className="flex flex-col gap-4 xl:col-span-8">
            {netWorth}
            <ReturnsSnapshot hasDollars={hasDollars} />
          </div>
          <div className="xl:col-span-4">
            <NextDaysCard hidden={hidden} />
          </div>
        </div>
      )}
      {(hasAccounts || finance.state.kind === "error") && (
        <ThisMonthCard hidden={hidden} finance={finance} />
      )}
      {/* Os avisos decidem sozinhos se aparecem; sem nenhum, o recolhido some (:has). */}
      <details className="bg-surface group rounded-2xl p-4 has-[>div:empty]:hidden">
        <summary className="text-brand flex min-h-11 cursor-pointer items-center text-sm font-medium">
          Avisos da carteira
        </summary>
        <div className="mt-3 flex flex-col gap-4">
          <BackupNotice />
          <SharedNotice />
          <AssumptionsReview />
          <StaleBalances holdings={data.holdings} />
          <StaleQuotes positions={data.positions} />
          <GoalMilestones currency={currency} />
        </div>
      </details>
      {/* Sem cotações, o convite fica só no "Hoje no mercado" (antes aparecia três vezes). */}
      {quotes && <MarketTape />}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="flex flex-col gap-4 xl:col-span-8">
          <Hero
            summary={summary}
            currencies={currencies}
            onCurrency={setChosen}
            hidden={hidden}
            hasMarket={data.quotes_requested && summary.market_value !== null}
          />
          {!netWorthOnTop && <ReturnsSnapshot hasDollars={hasDollars} />}
        </div>
        <div className="flex flex-col gap-6 xl:col-span-4">
          <TodayCard positions={positions} currency={currency} />
          <ReserveCard currency={currency} hidden={hidden} reserve={reserve} finance={finance} />
          {!netWorthOnTop && <NextDaysCard hidden={hidden} />}
        </div>
      </div>
      {showNetWorth && !isMain && (
        <p className="bg-surface text-muted rounded-2xl p-4 text-sm">
          O patrimônio líquido soma a carteira principal com a reserva e as contas de Finanças.
          Troque para a carteira principal no seletor do topo para vê-lo.
        </p>
      )}
      {netWorthOnTop && <NetWorthHistoryCard hidden={hidden} summary={summary} />}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        <div className="xl:col-span-8">
          <EvolutionCard currency={currency} assetClass={null} hidden={hidden} quotes={quotes} />
        </div>
        <div className="flex flex-col gap-6 xl:col-span-4">
          <WhereCard positions={positions} classes={classes} currency={currency} hidden={hidden} />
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
            limits,
            currency,
          })}
        />
      </div>
      <IncomeCard currency={currency} hidden={hidden} income={income} />
      <Glossary />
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
        <div className="flex items-center gap-1.5">
          <h1 id="patrimonio" className="text-on-panel-muted font-medium">
            Patrimônio estimado
          </h1>
          <TermHint term="Patrimônio estimado" className="text-on-panel-muted" />
        </div>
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

function IncomeCard({
  currency,
  hidden,
  income,
}: {
  currency: CurrencyCode;
  hidden: boolean;
  income: Loaded<api.IncomeOverview>;
}) {
  const { state, reload } = income;
  const summary =
    state.kind === "ready" ? state.data.summary.find((s) => s.currency === currency) : undefined;
  // Até o mês atual: o que ainda vai cair não é "recebido" nem empurra a janela. O
  // histórico inteiro serve à média móvel; o gráfico mostra os últimos 12 meses.
  const history =
    state.kind === "ready"
      ? state.data.months.filter((m) => m.currency === currency && m.month <= currentMonth())
      : [];
  const months = history.slice(-12);

  // O que ainda vai cair neste mês, empilhado sobre o recebido (o resto está em Proventos).
  const today = todayIso();
  const stillThisMonth =
    state.kind === "ready"
      ? sumMoney(
          state.data.events
            .filter(
              (e) =>
                e.currency === currency &&
                e.pay_date > today &&
                e.pay_date.startsWith(currentMonth()),
            )
            .map((e) => e.amount),
        )
      : "0.00";
  // A série da API soma o mês inteiro: no mês atual, o recebido é ela menos o que falta cair.
  const receivedAll = history.map((m) =>
    m.month === currentMonth() ? subtractMoney(m.amount, stillThisMonth) : m.amount,
  );
  const received = receivedAll.slice(-12);
  // Média móvel: em cada mês, a média dos 12 meses que terminam nele (menos no começo do
  // histórico). Mostra a tendência, em vez de um traço igual em todas as colunas.
  const rolling = rollingAverages(
    history.map((m, i) => ({ key: m.month, amount: receivedAll[i] })),
  ).slice(-12);
  const values = months.map((m, i) => ({
    got: toChartNumber(received[i]),
    soon: m.month === currentMonth() ? toChartNumber(stillThisMonth) : 0,
  }));
  const best = Math.max(0, ...values.map((v) => v.got));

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
          {summary.upcoming !== "0.00" && (
            <p className="text-sm">
              A receber: <strong>{formatMoney(summary.upcoming, currency, hidden)}</strong>
              <span className="text-muted"> (anunciado ou estimado, com data futura)</span>
            </p>
          )}
          <ColumnChart
            heightClass="h-52 sm:h-64"
            barClass="max-w-14"
            maxLabels={12}
            stacked
            ariaLabel="Proventos dos últimos 12 meses, com a média móvel de 12 meses e o que falta cair no mês"
            series={[
              { name: "Recebido", colorClass: "bg-series-1" },
              { name: "A receber neste mês", colorClass: "bg-series-2" },
              { name: "Média dos 12 meses até o mês", colorClass: "bg-ink", kind: "mark" },
            ]}
            markers={rolling.map((r) => toChartNumber(r.amount))}
            valueLabels={months.map((m, i) => {
              const current = m.month === currentMonth();
              if (hidden || (!current && values[i].got !== best) || best === 0) return null;
              return formatCompactMoney(values[i].got + values[i].soon, currency, false);
            })}
            formatTick={(value) => formatCompactMoney(value, currency, hidden)}
            columns={months.map((m, i) => ({
              key: m.month,
              label: formatMonth(m.month),
              title: formatMonthLong(m.month),
              values: [values[i].got, values[i].soon],
              texts: [
                formatMoney(m.amount, currency, hidden),
                formatMoney(m.month === currentMonth() ? stillThisMonth : "0.00", currency, hidden),
                formatMoney(rolling[i].amount, currency, hidden) +
                  (rolling[i].months < 12 ? ` (${rolling[i].months} meses)` : ""),
              ],
            }))}
          />
          <p className="text-muted text-xs">
            O traço de cada mês é a média dos 12 meses que terminam nele: subindo, a renda está
            crescendo. No começo do histórico, a média usa os meses que existem.
          </p>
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
function FinanceCard({
  hidden,
  finance: summary,
}: {
  hidden: boolean;
  finance: Loaded<api.FinanceSummary>;
}) {
  if (summary.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-36 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando Finanças do mês…</span>
      </div>
    );
  }
  if (summary.state.kind === "error") {
    return (
      <LoadError
        message={`Finanças do mês não carregou: ${summary.state.message}`}
        onRetry={summary.reload}
      />
    );
  }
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

/** Um recurso carregado pela Visão geral e repartido entre os cartões. */
type Loaded<T> = { state: Resource<T>; reload: () => Promise<void> };

function ReserveCard({
  currency,
  hidden,
  reserve,
  finance,
}: {
  currency: CurrencyCode;
  hidden: boolean;
  reserve: Loaded<ReserveOverview[]>;
  finance: Loaded<api.FinanceSummary>;
}) {
  if (reserve.state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-36 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando a reserva…</span>
      </div>
    );
  }
  if (reserve.state.kind === "error") {
    return <LoadError message={reserve.state.message} onRetry={reserve.reload} />;
  }
  const overview: ReserveOverview | undefined =
    reserve.state.data.find((o) => o.currency === currency) ?? reserve.state.data[0];
  // Pelo gasto real de Finanças (meses fechados), não pelo custo mensal digitado na meta.
  const realMonths =
    overview && overview.currency === "BRL" && finance.state.kind === "ready"
      ? reserveMonths(overview.current_value, realSpending(finance.state.data))
      : null;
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
          {realMonths && (
            <p className="text-muted text-sm">
              Cobre{" "}
              <span className="text-ink font-semibold tabular-nums">
                {hidden ? "•••••" : monthsLabel(realMonths)}
              </span>{" "}
              do seu gasto médio real.
            </p>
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

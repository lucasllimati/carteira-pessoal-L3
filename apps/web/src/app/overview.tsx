"use client";

import { useMoneyView, type MoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import { incomeInReais, portfolioInReais } from "@/lib/in-reais";
import { QuotesInvite } from "@/components/quotes-invite";
import { TermHint } from "@/components/term-hint";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useCallback, useEffect, useMemo, useState } from "react";

import { DarfAlertCard, useDarfAttentionCount } from "@/components/darf-attention";
import { AllocationList } from "@/components/allocation-list";
import { ActionsCard } from "@/components/actions-card";
import { ExemptionCard } from "@/components/exemption-card";
import { ColumnChart } from "@/components/charts/column-chart";
import { EmptyPortfolio, SignedMoney, SignedPercent } from "@/components/finance";
import { GoalMilestones } from "@/components/goal-milestones";
import { MonthNumbers } from "@/components/finance-month";
import { BudgetIcon, ReserveIcon } from "@/components/icons";
import { LoadError } from "@/components/load-error";
import { MarketTape } from "@/components/market-tape";
import { PortfolioFirstSteps } from "@/components/portfolio-first-steps";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { SalaryCard } from "@/components/salary-card";
import { StaleBalances } from "@/components/stale-balances";
import { StaleQuotes } from "@/components/stale-quotes";
import { DailyIncome } from "@/components/daily-income";
import { StartScreenPicker } from "@/components/start-screen";
import { Segmented } from "@/components/segmented";
import { useResource, type Resource } from "@/components/use-resource";
import { EvolutionCard } from "@/components/value-evolution-card";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { EmptyState, PendingLine, Pulse } from "@/components/card";
import { BackupNotice } from "@/components/backup-notice";
import { SharedNotice } from "@/components/shared-notice";
import { AssumptionsReview } from "@/components/assumptions-review";
import { MonthCloseReminder } from "@/components/month-close-reminder";
import { NextDaysCard } from "./next-days-card";
import { ReturnsSnapshot } from "./returns-snapshot";
import { allAlerts, belowCeiling, portfolioAlerts } from "@/lib/alerts";
import * as api from "@/lib/api";
import type { ClassSlice, CurrencySummary, Holding, Position, ReserveOverview } from "@/lib/api";
import { classKey, classNameOf } from "@/lib/class-key";
import { progressPercent, subtractMoney, sumMoney } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import { todayIso } from "@/lib/forms";
import { balanceDates } from "@/lib/holdings";
import { dayMovers } from "@/lib/movers";
import { liquidReserve, monthsLabel, realSpending, reserveMonths } from "@/lib/insights";
import { rollingAverages } from "@/lib/chart-stats";
import { averageNote, estimatedNote } from "@/lib/income-story";
import { overviewStory } from "@/lib/overview-story";
import { gainSummary, returnsInReais } from "@/lib/returns";
import type { CurrencyCode } from "@/lib/format";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  toChartNumber,
} from "@/lib/format";
import { useBelowBook } from "@/components/use-watch-reports";
import { count } from "@/lib/plural";
import { whenFree } from "@/lib/when-free";
import { IssuesNotice } from "@/components/issues-notice";
import { PendingCostNote } from "@/components/pending-cost-note";
import { AssetName } from "@/components/asset-name";
import { BTN_LINK, CARD } from "@/components/ui";

const NO_WATCH: api.WatchItem[] = [];

export function Overview() {
  const { data, hidden, status, offline, quotes, activePortfolio, activePortfolioId, refresh } =
    usePortfolio();
  const currencies = useMemo(() => data?.summary.map((s) => s.currency) ?? [], [data]);
  const view = useMoneyView(currencies);
  const loadWatch = useCallback(() => api.getWatchlist(quotes), [quotes]);
  const watch = useResource(loadWatch);
  const belowBook = useBelowBook(watch.state.kind === "ready" ? watch.state.data.items : NO_WATCH);
  // Carregados uma vez e repartidos: a reserva usa Finanças (gasto médio) e o cartão de
  // proventos usa o resumo. O patrimônio líquido fica na página Patrimônio.
  const reserve = useResource(api.getReserve);
  const loadFinance = useCallback(() => api.getFinanceSummary(currentMonth()), []);
  const finance = useResource(loadFinance);
  const income = useResource(api.getIncome);
  const limits = useConcentrationLimits();
  const reminder = useResource(api.getRebalanceReminder).state;
  // Uma busca só da rentabilidade: "Quanto a bolsa rendeu" e a frase-resumo do topo.
  const anyDollars = currencies.includes("USD");
  const loadReturns = useCallback(
    () => (quotes ? whenFree(() => returnsInReais(anyDollars)) : Promise.resolve(null)),
    [quotes, anyDollars],
  );
  const returns = useResource(loadReturns);
  const darf = useDarfAttentionCount();

  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? (
      <OverviewSkeleton label={status.message} />
    ) : (
      <EmptyPortfolio />
    );
  }
  const { currency, rate } = view;
  // "Tudo": os totais usam a carteira já somada em reais; as listas, cada ativo na sua moeda.
  const shown = rate === null ? data : portfolioInReais(data, rate);
  const incomeShown = incomeIn(income, rate);
  const summary = shown.summary.find((s) => s.currency === currency);
  if (!summary) {
    // Nada no patrimônio; se já houver reserva, ela aparece embaixo do convite.
    const hasReserve = data.holdings.some((h) => h.is_emergency_reserve);
    // Quem só usa Finanças (carteira principal vazia e alguma conta) abre direto em
    // Finanças: a Visão geral é dos investimentos. Uma carteira extra vazia mostra o convite.
    const onlyFinance =
      (activePortfolio ? activePortfolio.is_main : activePortfolioId === null) &&
      finance.state.kind === "ready" &&
      finance.state.data.accounts.some((a) => !a.archived);
    if (onlyFinance) return <GoToFinances />;
    return (
      <div className="flex flex-col gap-6">
        {finance.state.kind === "loading" ? (
          <h1 className="sr-only">Visão geral</h1>
        ) : (
          <>
            <EmptyPortfolio />
            <StartScreenPicker />
          </>
        )}
        {hasReserve && (
          <ReserveCard currency="BRL" hidden={hidden} reserve={reserve} finance={finance} />
        )}
        <FinanceCard hidden={hidden} finance={finance} />
      </div>
    );
  }
  const inView = <T extends { currency: CurrencyCode }>(items: T[]) =>
    items.filter((item) => view.all || item.currency === currency);
  const positions = inView(data.positions);
  const classes = inView(data.classes);
  const only = view.all ? null : currency;
  const watchItems = watch.state.kind === "ready" ? watch.state.data.items : [];
  const alertInput = {
    positions: data.positions,
    classes: data.classes,
    watch: watchItems,
    belowBook,
    tickerTargets: data.ticker_targets,
    limits,
    reminder: reminder.kind === "ready" ? reminder.data : null,
  };
  const story = overviewStory({
    month:
      currency === "BRL" &&
      returns.state.kind === "ready" &&
      returns.state.data &&
      !returns.state.data.fx_missing
        ? (gainSummary(returns.state.data, todayIso())?.month ?? null)
        : null,
    incomeThisMonth:
      incomeShown.state.kind === "ready"
        ? (incomeShown.state.data.summary.find((s) => s.currency === currency)?.this_month ?? null)
        : null,
    // A regra do selo do menu, só na moeda escolhida (a frase fala dela).
    belowCeiling: belowCeiling(positions, todayIso()).length,
    currency,
    hidden,
  });

  // A história dos investimentos: o patrimônio primeiro, as pendências em uma linha,
  // quanto rendeu, onde está, oportunidades e
  // proventos. Patrimônio líquido e o mês de Finanças ficam nas páginas deles.
  return (
    <div className="flex flex-col gap-6">
      {/* Sem cotações, o convite fica só no "Hoje no mercado" (antes aparecia três vezes). */}
      {quotes && <MarketTape />}
      <DailyIncome onChanged={() => Promise.all([income.reload(), refresh()])} />
      {/* No celular a ordem é a do dia a dia (revisão 2026-12-14): o número, os próximos 7
          dias, os proventos e as oportunidades; o resto depois. Abaixo de `xl` as colunas
          viram `contents` e cada cartão leva a sua ordem; no `xl` volta o painel. */}
      <div className="flex flex-col gap-6 xl:grid xl:grid-cols-12">
        <div className="contents xl:col-span-8 xl:flex xl:flex-col xl:gap-6">
          <Slot className="order-1 xl:order-none">
            <Hero
              summary={summary}
              positions={shown.positions}
              holdings={shown.holdings}
              view={view}
              hidden={hidden}
              hasMarket={data.quotes_requested && summary.market_value !== null}
            />
          </Slot>
          <Slot className="order-1 xl:order-none">
            <PendingLine urgent={overdueText(darf)}>
              <DarfAlertCard />
              <ExemptionCard />
              <IssuesNotice />
              <BackupNotice />
              <SharedNotice />
              <MonthCloseReminder />
              <AssumptionsReview />
              <StaleBalances holdings={data.holdings} />
              <StaleQuotes positions={data.positions} />
              <GoalMilestones currency={only} />
            </PendingLine>
          </Slot>
          <Slot className="order-1 xl:order-none">
            {finance.state.kind === "ready" && (
              <SalaryCard summary={finance.state.data} hidden={hidden} quotes={quotes} />
            )}
          </Slot>
          <Slot className="order-1 xl:order-none">
            <PortfolioFirstSteps classTargets={data.classes.some((c) => c.target_pct !== null)} />
          </Slot>
          <Slot className="order-1 xl:order-none">
            <div className="flex flex-col items-start gap-1">
              {story && <p className="font-display text-lg leading-snug text-pretty">{story}</p>}
              <Link href="/resumo" className={BTN_LINK}>
                Ver o resumo da semana
              </Link>
            </div>
          </Slot>
          {/* O número e, logo abaixo, como ele chegou até aqui: as colunas ficam com a
              mesma altura e o painel não sobra sozinho ao lado de três cartões. */}
          <Slot className="order-5 xl:order-none">
            <EvolutionCard
              currency={currency}
              rate={rate}
              assetClass={null}
              hidden={hidden}
              quotes={quotes}
            />
          </Slot>
          {/* Sem cotações não há rendimento a mostrar, e o convite já está em "Hoje no mercado". */}
          {quotes && (
            <Slot className="order-6 xl:order-none">
              <ReturnsSnapshot returns={returns.state} reload={returns.reload} />
            </Slot>
          )}
          <Slot className="order-3 xl:order-none">
            <IncomeCard currency={currency} hidden={hidden} income={incomeShown} />
          </Slot>
        </div>
        <div className="contents xl:col-span-4 xl:flex xl:flex-col xl:gap-6">
          <Slot className="order-2 xl:order-none">
            <ActionsCard
              alerts={
                view.all
                  ? allAlerts(alertInput, shown)
                  : portfolioAlerts({ ...alertInput, currency })
              }
              positions={positions}
              classes={classes}
              watch={watchItems}
              currency={only}
              hidden={hidden}
              quotes={quotes}
              limits={limits}
            />
          </Slot>
          <Slot className="order-7 xl:order-none">
            <TodayCard positions={positions} rate={rate} />
          </Slot>
          <Slot className="order-8 xl:order-none">
            <ReserveCard currency={currency} hidden={hidden} reserve={reserve} finance={finance} />
          </Slot>
          <Slot className="order-9 xl:order-none">
            <WhereCard
              positions={shown.positions.filter((p) => p.currency === currency)}
              classes={shown.classes.filter((c) => c.currency === currency)}
              currency={currency}
              hidden={hidden}
            />
          </Slot>
          <Slot className="order-2 xl:order-none">
            <NextDaysCard hidden={hidden} />
          </Slot>
        </div>
      </div>
    </div>
  );
}

/**
 * Um cartão da Visão geral com a sua ordem no celular (`order-*`, e `xl:order-none` no
 * painel). Some quando o cartão não desenha nada, para não sobrar um vão no meio; o
 * cartão estica para a altura da linha da grade.
 */
function Slot({ className, children }: { className: string; children: ReactNode }) {
  return <div className={`flex flex-col empty:hidden [&>*]:flex-1 ${className}`}>{children}</div>;
}

/** Quem só usa Finanças: vai direto para Finanças (a Visão geral é dos investimentos). */
function GoToFinances() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/financas");
  }, [router]);
  return <OverviewSkeleton label="Abrindo Finanças…" />;
}

function Hero({
  summary,
  positions,
  holdings,
  view,
  hidden,
  hasMarket,
}: {
  summary: CurrencySummary;
  positions: Position[];
  holdings: Holding[];
  view: MoneyView;
  hidden: boolean;
  hasMarket: boolean;
}) {
  const { currency } = summary;
  const hasHoldings = summary.holdings_value !== "0.00";
  const balance = balanceDates(
    holdings.filter((h) => h.currency === currency && !h.is_emergency_reserve),
  );
  return (
    <section
      aria-labelledby="patrimonio"
      className="bg-panel text-on-panel rounded-[28px] px-6 pt-6 pb-7 sm:px-9 sm:pt-8 sm:pb-9"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-1.5">
          <h1 id="patrimonio" className="text-on-panel-muted font-medium">
            Investido hoje
          </h1>
          <TermHint term="Investido hoje" className="text-on-panel-muted" />
        </div>
        <MoneyFilter view={view} tone="panel" align="end" />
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
            na bolsa, em relação ao que você pagou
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
              `; ${count(summary.positions_without_quote, "ativo sem cotação entra", "ativos sem cotação entram")} pelo custo`}
            .
          </>
        ) : (
          "Na bolsa, valor a preço de custo, sem cotação do dia."
        )}
        {hasHoldings && " A reserva de emergência fica fora deste total."}
        <PendingCostNote positions={positions} currency={currency} />
      </p>
      <dl
        className={`border-panel-line mt-8 grid grid-cols-2 gap-6 border-t pt-5 ${hasHoldings ? "sm:grid-cols-4" : "sm:max-w-lg"}`}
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
              {balance && <dd className="text-on-panel-muted text-xs">{balance}</dd>}
            </div>
          </>
        )}
        <div className="flex flex-col gap-1">
          <dt className="text-on-panel-muted text-sm">
            {hasHoldings ? "Custo da bolsa" : "Valor aplicado (custo)"}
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
        <Segmented
          label="Agrupar por"
          value={view}
          onChange={setView}
          options={[
            { value: "classes", label: "Por classe" },
            { value: "assets", label: "Por ativo" },
          ]}
        />
      </div>
      {view === "assets" ? (
        <div className="flex flex-col gap-4">
          <AllocationList positions={positions} currency={currency} hidden={hidden} />
          <p className="text-muted text-xs">
            O % é sobre a carteira inteira. Renda fixa e outros aparecem em &quot;Por classe&quot;.
          </p>
        </div>
      ) : (
        <ol className="flex flex-col gap-3.5">
          {[...held]
            .sort((a, b) => toChartNumber(b.weight_pct) - toChartNumber(a.weight_pct))
            .map((slice) => {
              return (
                <li
                  key={classKey(slice)}
                  className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1.5 @lg:grid-cols-[7rem_minmax(0,1fr)_4.5rem_7.5rem]"
                >
                  <span className="truncate text-sm font-semibold">{classNameOf(slice)}</span>
                  <span className="text-right text-sm tabular-nums @lg:order-last">
                    {formatMoney(slice.current_value, currency, hidden)}
                  </span>
                  <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                    <span
                      className="bg-chart block h-full rounded-full"
                      style={{
                        // A trilha é a carteira inteira: 40% enche 40%.
                        width: `${Math.max(toChartNumber(slice.weight_pct), 1.5)}%`,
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

/** Os proventos na moeda da tela: em "Tudo", somados em reais. */
function incomeIn(
  income: Loaded<api.IncomeOverview>,
  rate: string | null,
): Loaded<api.IncomeOverview> {
  if (rate === null || income.state.kind !== "ready") return income;
  return { ...income, state: { kind: "ready", data: incomeInReais(income.state.data, rate) } };
}

/** Maiores variações do dia; sem cotações, explica o que ligar e o que sai do computador. */
function TodayCard({ positions, rate }: { positions: Position[]; rate: string | null }) {
  const { quotes, hidden } = usePortfolio();
  const movers = dayMovers(positions, rate);

  return (
    <section aria-labelledby="hoje" className="bg-surface rounded-2xl p-5 sm:p-6">
      <h2 id="hoje" className="font-display mb-4 text-lg font-semibold">
        Hoje no mercado
      </h2>
      {!quotes ? (
        <QuotesInvite reason="Ligue as cotações para ver valor de mercado, resultado, a variação do dia e indicadores como dólar e Ibovespa." />
      ) : movers.length === 0 ? (
        <p className="text-muted text-sm">Sem variação disponível para estes ativos agora.</p>
      ) : (
        <ul className="divide-line -my-2.5 divide-y">
          {movers.map((p) => (
            <li key={p.ticker} className="flex items-center gap-3 py-2.5 text-sm">
              <span className="min-w-0 flex-1 font-semibold">
                {p.ticker}
                <AssetName name={p.name} ticker={p.ticker} />
              </span>
              <span className="text-muted tabular-nums">
                {p.market_price && formatMoney(p.market_price, p.currency, hidden)}
              </span>
              <span className="flex min-w-20 flex-col items-end font-medium">
                <SignedPercent value={p.day_change_pct ?? "0"} />
                {p.day_change !== null && (
                  <span className="text-xs font-normal">
                    <SignedMoney amount={p.day_change} currency={p.currency} hidden={hidden} />
                  </span>
                )}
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
  const estimated = summary
    ? estimatedNote(summary.estimated_12_months, (value) => formatMoney(value, currency, hidden))
    : null;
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
    <section aria-labelledby="proventos-resumo" className={CARD}>
      <div className="flex items-baseline justify-between gap-3">
        <h2 id="proventos-resumo" className="font-display text-lg font-semibold">
          Proventos
        </h2>
        <Link href="/proventos" className={BTN_LINK}>
          Ver tudo
        </Link>
      </div>
      {state.kind === "loading" && (
        <Pulse label="Carregando os proventos…" className="bg-mist h-36 rounded-xl" />
      )}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      )}
      {state.kind === "ready" && !summary && (
        <EmptyState action={{ label: "Importar o extrato da B3", href: "/importar" }}>
          Nenhum provento ainda. Importe o Excel de Movimentação da B3 ou registre à mão em
          Proventos.
        </EmptyState>
      )}
      {summary && (
        <>
          <dl className="grid grid-cols-2 gap-4">
            <div>
              <dt className="text-muted text-sm">12 meses fechados</dt>
              <dd className="font-display text-2xl font-semibold tabular-nums">
                {formatMoney(summary.last_12_months, currency, hidden)}
              </dd>
              {estimated && <dd className="text-muted text-xs">{estimated}</dd>}
            </div>
            <div>
              <dt className="text-muted text-sm">Média por mês</dt>
              <dd className="font-display text-2xl font-semibold tabular-nums">
                {formatMoney(summary.monthly_average, currency, hidden)}
              </dd>
              {summary.average_months < 12 && (
                <dd className="text-muted text-xs">{averageNote(summary.average_months)}</dd>
              )}
            </div>
          </dl>
          {summary.upcoming !== "0.00" && (
            <p className="text-sm">
              A receber: <strong>{formatMoney(summary.upcoming, currency, hidden)}</strong>
              <span className="text-muted"> (anunciado ou estimado, com data futura)</span>
            </p>
          )}
          <ColumnChart
            table={false}
            hidden={hidden}
            heightClass="h-52 sm:h-64"
            barClass="max-w-14"
            maxLabels={12}
            stacked
            compare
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

/** Só o que já venceu entra na linha das pendências; o resto se lê ao abrir. */
function overdueText(darf: { count: number; overdue: boolean }): string | null {
  return darf.overdue ? "há DARF vencido sem pagamento" : null;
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
    <section aria-labelledby="financas-card" className={CARD}>
      <div className="flex items-center justify-between gap-3">
        <h2 id="financas-card" className="flex items-center gap-2 font-semibold">
          <BudgetIcon className="text-brand size-5" />
          Finanças do mês
        </h2>
        <Link href="/financas" className={BTN_LINK}>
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
      ? reserveMonths(liquidReserve(overview), realSpending(finance.state.data))
      : null;
  return (
    <section aria-labelledby="reserva-card" className={CARD}>
      <div className="flex items-center justify-between gap-3">
        <h2 id="reserva-card" className="flex items-center gap-2 font-semibold">
          <ReserveIcon className="text-brand size-5" />
          Reserva de emergência
        </h2>
        <Link href="/reserva" className={BTN_LINK}>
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

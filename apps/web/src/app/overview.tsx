"use client";

import { useMoneyView } from "@/components/use-money-view";
import { incomeInReais, portfolioInReais } from "@/lib/in-reais";
import { QuotesInvite } from "@/components/quotes-invite";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useMemo } from "react";

import { DarfAlertCard, useDarfAttentionCount } from "@/components/darf-attention";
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
import { IncomeMonthSum } from "@/components/income-month-sum";
import { StartScreenPicker } from "@/components/start-screen";
import { useResource, type Resource } from "@/components/use-resource";
import { EvolutionView, useValueHistory } from "@/components/value-evolution-card";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { EmptyState, PendingLine, Pulse } from "@/components/card";
import { BackupNotice } from "@/components/backup-notice";
import { SharedNotice } from "@/components/shared-notice";
import { AssumptionsReview } from "@/components/assumptions-review";
import { MonthCloseReminder } from "@/components/month-close-reminder";
import { NextDaysCard } from "./next-days-card";
import { GrowthCard } from "./growth-card";
import { Hero, OverviewKpis } from "./overview-hero";
import { ReturnsSnapshot } from "./returns-snapshot";
import { WhereCard } from "@/components/where-card";
import { heldIncome, portfolioYield, portfolioYieldOnCost } from "@/lib/income-yield";
import { allAlerts, belowCeiling, portfolioAlerts } from "@/lib/alerts";
import * as api from "@/lib/api";
import type { Position, ReserveOverview } from "@/lib/api";
import { progressPercent, subtractMoney, sumMoney } from "@/lib/decimal";
import { currentMonth } from "@/lib/finance";
import { todayIso } from "@/lib/forms";
import { dayMovers } from "@/lib/movers";
import { liquidReserve, monthsLabel, realSpending, reserveMonths } from "@/lib/insights";
import { rollingAverages } from "@/lib/chart-stats";
import { incomeMonth, MONTH_SERIES } from "@/lib/income-month";
import { averageNote, estimatedNote } from "@/lib/income-story";
import { overviewStory } from "@/lib/overview-story";
import { gainSummary, returnsInReais } from "@/lib/returns";
import type { CurrencyCode } from "@/lib/format";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { useBelowBook } from "@/components/use-watch-reports";
import { whenFree } from "@/lib/when-free";
import { IssuesNotice } from "@/components/issues-notice";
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
  const priceAlerts = useResource(useCallback(() => api.getPriceAlerts(quotes), [quotes]));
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
  // Uma leitura só da série: o desenho do topo, a Evolução e o Crescimento.
  const history = useValueHistory({
    currency: view.currency,
    rate: view.rate,
    assetClass: null,
    quotes,
  });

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
    priceAlerts: priceAlerts.state.kind === "ready" ? priceAlerts.state.data : [],
    tickerTargets: data.ticker_targets,
    limits,
    reminder: reminder.kind === "ready" ? reminder.data : null,
  };
  const incomeData = incomeShown.state.kind === "ready" ? incomeShown.state.data : null;
  const incomeSummary = incomeData?.summary.find((s) => s.currency === currency);
  // Só o que a carteira tem hoje, pelas cotas de hoje: a mesma base da tela de Proventos.
  const heldYear = heldIncome(
    (incomeData?.tickers ?? []).filter((t) => t.currency === currency),
    positions.map((p) => p.ticker),
  );
  const story = overviewStory({
    month:
      currency === "BRL" &&
      returns.state.kind === "ready" &&
      returns.state.data &&
      !returns.state.data.fx_missing
        ? (gainSummary(returns.state.data, todayIso())?.month ?? null)
        : null,
    incomeThisMonth: incomeSummary?.this_month ?? null,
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
      <Hero
        summary={summary}
        positions={shown.positions}
        holdings={shown.holdings}
        view={view}
        hidden={hidden}
        hasMarket={data.quotes_requested && summary.market_value !== null}
        points={history.state.kind === "ready" ? history.state.data.points : []}
      />
      <OverviewKpis
        summary={summary}
        income={incomeSummary ?? null}
        returns={returns.state.kind === "ready" ? returns.state.data : null}
        yields={{
          dividend: incomeSummary ? portfolioYield(heldYear, summary) : null,
          onCost: incomeSummary ? portfolioYieldOnCost(heldYear, summary.total_cost) : null,
        }}
        hidden={hidden}
        wholeReturn={anyDollars && !view.all}
      />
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
      {finance.state.kind === "ready" && (
        <SalaryCard summary={finance.state.data} hidden={hidden} quotes={quotes} />
      )}
      <PortfolioFirstSteps classTargets={data.classes.some((c) => c.target_pct !== null)} />
      <div className="flex flex-col items-start gap-1">
        {story && <p className="font-display text-lg leading-snug text-pretty">{story}</p>}
        <Link href="/resumo" className={BTN_LINK}>
          Ver o resumo da semana
        </Link>
      </div>
      {/* Pares de mesma altura. No celular, uma coluna na ordem do dia a dia: o que fazer, os
          próximos dias, os proventos e a evolução; o resto depois. */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2 [&>*]:min-w-0">
        <ActionsCard
          alerts={
            view.all ? allAlerts(alertInput, shown) : portfolioAlerts({ ...alertInput, currency })
          }
          positions={positions}
          classes={classes}
          watch={watchItems}
          currency={only}
          hidden={hidden}
          quotes={quotes}
          limits={limits}
        />
        <NextDaysCard hidden={hidden} />
        <IncomeCard currency={currency} hidden={hidden} income={incomeShown} />
        <EvolutionView
          currency={currency}
          rate={rate}
          assetClass={null}
          hidden={hidden}
          quotes={quotes}
          history={history}
        />
        {/* Sem cotações não há rendimento a mostrar, e o convite já está em "Hoje no mercado". */}
        {quotes && <ReturnsSnapshot returns={returns.state} reload={returns.reload} />}
        {quotes && (
          <GrowthCard
            history={history.state}
            reload={history.reload}
            currency={currency}
            hidden={hidden}
          />
        )}
        <WhereCard
          positions={shown.positions.filter((p) => p.currency === currency)}
          classes={shown.classes.filter((c) => c.currency === currency)}
          own={{ positions, classes }}
          watch={watchItems}
          currency={currency}
          hidden={hidden}
        />
        <div className="flex flex-col gap-6 [&>*:first-child]:flex-1">
          <TodayCard positions={positions} rate={rate} />
          <ReserveCard currency={currency} hidden={hidden} reserve={reserve} finance={finance} />
        </div>
      </div>
    </div>
  );
}

/** Quem só usa Finanças: vai direto para Finanças (a Visão geral é dos investimentos). */
function GoToFinances() {
  const router = useRouter();
  useEffect(() => {
    router.replace("/financas");
  }, [router]);
  return <OverviewSkeleton label="Abrindo Finanças…" />;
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

  const today = todayIso();
  // O que falta cair neste mês, empilhado sobre o recebido: o confirmado e a projeção.
  const expected =
    state.kind === "ready"
      ? incomeMonth(
          state.data.events.filter((e) => e.currency === currency),
          state.data.this_month.find((m) => m.currency === currency),
          today,
        )
      : null;
  const ahead = expected !== null && expected.total !== expected.received;
  // Nada caiu nem foi lançado ainda: o mês em curso entra assim mesmo, com a projeção.
  if (ahead && history.length > 0 && history.at(-1)?.month !== currentMonth())
    history.push({ month: currentMonth(), currency, amount: "0.00" });
  const months = history.slice(-12);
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
  // O mês em curso ainda vai encher: o traço dele é a média dos meses já fechados.
  if (months.at(-1)?.month === currentMonth() && rolling.length > 1)
    rolling[rolling.length - 1] = rolling[rolling.length - 2];
  const values = months.map((m, i) => {
    const current = m.month === currentMonth();
    return {
      got: toChartNumber(received[i]),
      soon: current && expected ? toChartNumber(expected.sure) : 0,
      guess: current && expected ? toChartNumber(expected.guess) : 0,
    };
  });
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
          {expected && ahead && (
            <div className="bg-mist/50 flex flex-col gap-2 rounded-xl p-3">
              <h3 className="text-sm font-semibold">
                O que esperar em {formatMonthLong(currentMonth())}
              </h3>
              <IncomeMonthSum
                month={expected}
                money={(value) => formatMoney(value, currency, hidden)}
                hidden={hidden}
              />
            </div>
          )}
          <ColumnChart
            table={false}
            hidden={hidden}
            heightClass="h-52 sm:h-64"
            barClass="max-w-14"
            stacked
            compare
            ariaLabel="Proventos dos últimos 12 meses, com a média móvel de 12 meses e o que se espera do mês em curso"
            series={[
              MONTH_SERIES.received,
              MONTH_SERIES.sure,
              MONTH_SERIES.guess,
              { name: "Média dos 12 meses até o mês", colorClass: "bg-ink", kind: "mark" },
            ]}
            markers={rolling.map((r) => toChartNumber(r.amount))}
            valueLabels={months.map((m, i) => {
              const current = m.month === currentMonth();
              if (hidden || (!current && values[i].got !== best) || best === 0) return null;
              return formatCompactMoney(
                values[i].got + values[i].soon + values[i].guess,
                currency,
                false,
              );
            })}
            formatTick={(value) => formatCompactMoney(value, currency, hidden)}
            extraNames={["Total do mês"]}
            columns={months.map((m, i) => ({
              key: m.month,
              label: formatMonth(m.month),
              title: formatMonthLong(m.month),
              values: [values[i].got, values[i].soon, values[i].guess],
              extras: [
                formatMoney(
                  m.month === currentMonth() && expected ? expected.total : m.amount,
                  currency,
                  hidden,
                ),
              ],
              texts: [
                formatMoney(received[i], currency, hidden),
                ...(["sure", "guess"] as const).map((part) =>
                  m.month === currentMonth() && expected
                    ? formatMoney(expected[part], currency, hidden)
                    : "—",
                ),
                formatMoney(rolling[i].amount, currency, hidden) +
                  (rolling[i].months < 12 ? ` (${rolling[i].months} meses)` : ""),
              ],
            }))}
          />
          <p className="text-muted text-xs">
            O traço de cada mês é a média dos 12 meses que terminam nele: subindo, a renda está
            crescendo. No mês em curso, vale a dos meses fechados; no começo do histórico, a média
            usa os meses que existem.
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

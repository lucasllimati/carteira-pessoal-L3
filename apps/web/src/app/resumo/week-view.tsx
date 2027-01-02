"use client";

import { useMoneyView } from "@/components/use-money-view";
import { MoneyFilter } from "@/components/currency-switch";
import { contributionsIn } from "@/lib/both-currencies";
import { portfolioInReais } from "@/lib/in-reais";
import { useCallback, useMemo, useState } from "react";

import { ResultBreakdown } from "@/app/analise/result-sources-card";
import { NextDaysCard } from "@/app/next-days-card";
import { Card, CardHeader, Skeleton } from "@/components/card";
import { ALL_CLASSES, ClassFilter } from "@/components/class-filter";
import { DarfAlertCard } from "@/components/darf-attention";
import { AlertsCard, TopOpportunitiesCard } from "@/components/dashboard-cards";
import { EmptyScreen } from "@/components/finance";
import { FundAlertsCard } from "@/components/fund-alerts-card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { PortfolioUnavailable } from "@/components/service-status";
import { Story } from "@/components/story";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { useResource } from "@/components/use-resource";
import { allAlerts, belowCeiling, portfolioAlerts } from "@/lib/alerts";
import * as api from "@/lib/api";
import { type ClassKey, classKey, heldClasses } from "@/lib/class-key";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { useBelowBook } from "@/components/use-watch-reports";
import { count } from "@/lib/plural";
import type { ContributionRow } from "@/lib/result-sources";
import { whenFree } from "@/lib/when-free";
import { WeekMoneyCard } from "./week-money-card";
import { weekIncome, weekStart, weekStory } from "@/lib/weekly";

const NO_WATCH: api.WatchItem[] = [];

/**
 * Resumo da semana (plano 2026-12-11, P3): numa tela, o que a carteira ganhou e recebeu
 * nos últimos 7 dias, o que vem nos próximos 7, as oportunidades e o que está pendente.
 * Junta cartões que já existem em outras telas; não tem conta própria além da frase.
 */
export function WeekView() {
  const { data, hidden, offline, quotes, status } = usePortfolio();
  const currencies = useMemo(
    () => [
      ...new Set([...(data?.positions ?? []), ...(data?.realized ?? [])].map((p) => p.currency)),
    ],
    [data],
  );
  const view = useMoneyView(currencies);
  const [chosen, setChosen] = useState<ClassKey | null>(null);
  const loadWatch = useCallback(() => api.getWatchlist(quotes), [quotes]);
  const watch = useResource(loadWatch);
  const priceAlerts = useResource(useCallback(() => api.getPriceAlerts(quotes), [quotes]));
  const belowBook = useBelowBook(watch.state.kind === "ready" ? watch.state.data.items : NO_WATCH);
  const loadIssues = useCallback(() => whenFree(() => api.getPortfolioIssues(quotes)), [quotes]);
  const issues = useResource(loadIssues);
  const limits = useConcentrationLimits();
  const reminder = useResource(api.getRebalanceReminder).state;

  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? (
      <Skeleton label="Carregando o resumo da semana…" className="h-96" />
    ) : (
      <EmptyScreen title="A sua semana aparece aqui">
        Quanto a carteira ganhou em 7 dias, os proventos que caíram e o que pede atenção. Comece
        importando o extrato da B3 ou lançando uma compra.
      </EmptyScreen>
    );
  }
  if (data.positions.length === 0 && data.realized.length === 0) {
    return (
      <div className="flex flex-col gap-6">
        <h1 className="sr-only">Resumo da semana</h1>
        <EmptyScreen title="A sua semana aparece aqui">
          Quanto a carteira ganhou em 7 dias, os proventos que caíram e o que pede atenção. Comece
          importando o extrato da B3 ou lançando uma compra.
        </EmptyScreen>
        <WeekMoneyCard hidden={hidden} />
        <NextDaysCard hidden={hidden} />
      </div>
    );
  }
  const { currency, rate } = view;
  const classes = heldClasses(data.positions, data.custom_classes, view.all ? null : currency);
  // Trocar de moeda pode tirar a classe da lista: aí valem todas.
  const assetClass = classes.some((c) => classKey(c) === chosen) ? chosen : null;
  const positions = data.positions.filter(
    (p) =>
      (view.all || p.currency === currency) && (assetClass === null || classKey(p) === assetClass),
  );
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
  const toCheck = issues.state.kind === "ready" ? issues.state.data.items.length : 0;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="sr-only">Resumo da semana</h1>
          <p className="text-muted text-sm">
            O que aconteceu de {formatDate(weekStart(todayIso()))} até hoje, o que vem por aí e o
            que pede a sua atenção.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <ClassFilter
            classes={classes}
            value={assetClass}
            onChange={(next) => setChosen(next === ALL_CLASSES ? null : next)}
          />
          <MoneyFilter view={view} />
        </div>
      </div>
      <DarfAlertCard />
      {!quotes && (
        <QuotesInvite
          tone="warn"
          reason="Ligue as cotações para ver quanto a carteira ganhou na semana e as oportunidades."
        />
      )}
      <WeekResult
        key={view.value}
        currency={currency}
        rate={rate}
        hidden={hidden}
        quotes={quotes}
        assetClass={assetClass}
        belowCeiling={belowCeiling(positions, todayIso()).length}
      />
      <WeekMoneyCard hidden={hidden} />
      <div className="grid items-stretch gap-6 lg:grid-cols-2">
        <NextDaysCard hidden={hidden} />
        <TopOpportunitiesCard
          positions={positions}
          watch={watchItems}
          currency={view.all ? null : currency}
          hidden={hidden}
          quotes={quotes}
          limits={limits}
        />
      </div>
      <FundAlertsCard funds={positions} quiet />
      {toCheck > 0 && (
        <Card labelledBy="conferir">
          <CardHeader
            id="conferir"
            title={`${count(toCheck, "coisa", "coisas")} para conferir nos lançamentos`}
            action={{ label: "Ver em Posições", href: "/carteira" }}
          />
          <p className="text-muted text-sm">
            Algo pode estar deixando o preço médio, os proventos ou o resultado errado.
          </p>
        </Card>
      )}
      {issues.state.kind === "error" && (
        <LoadError
          message={`A conferência dos lançamentos não carregou: ${issues.state.message}`}
          onRetry={issues.reload}
        />
      )}
      <AlertsCard
        alerts={
          rate === null
            ? portfolioAlerts({ ...alertInput, currency })
            : allAlerts(alertInput, portfolioInReais(data, rate))
        }
      />
    </div>
  );
}

/** A frase da semana, de onde veio o resultado e os proventos que caíram. */
function WeekResult({
  currency,
  rate,
  hidden,
  quotes,
  assetClass,
  belowCeiling: opportunities,
}: {
  currency: CurrencyCode;
  rate: string | null;
  hidden: boolean;
  quotes: boolean;
  assetClass: ClassKey | null;
  belowCeiling: number;
}) {
  const since = weekStart(todayIso());
  const load = useCallback(
    () => contributionsIn(currency, rate, { since }, quotes),
    [currency, rate, since, quotes],
  );
  const { state, reload } = useResource(load);
  if (state.kind === "error") {
    return <LoadError message={`A semana não carregou: ${state.message}`} onRetry={reload} />;
  }
  // Ao ligar as cotações, a resposta anterior (pelo custo) não vale como ganho.
  if (state.kind === "loading" || state.data.quotes_requested !== quotes) {
    return <Skeleton label="Somando a sua semana…" className="h-72" />;
  }
  const { start } = state.data;
  const assets = state.data.assets.filter((a) => assetClass === null || classKey(a) === assetClass);
  return (
    <>
      <Story
        text={weekStory({
          assets,
          currency,
          quotes,
          belowCeiling: opportunities,
          hidden,
          oneClass: assetClass !== null,
        })}
      />
      <div className={`grid items-stretch gap-6 ${quotes ? "lg:grid-cols-3" : ""}`}>
        {quotes && (
          <Card labelledBy="ganho-semana" className="lg:col-span-2">
            <CardHeader
              id="ganho-semana"
              title="Ganho na semana"
              action={{ label: "Ver análise", href: "/analise" }}
            />
            <ResultBreakdown
              assets={assets}
              assetClass={null}
              currency={currency}
              hidden={hidden}
              since={start}
            />
          </Card>
        )}
        <WeekIncomeCard assets={assets} currency={currency} hidden={hidden} />
      </div>
    </>
  );
}

export function WeekIncomeCard({
  assets,
  currency,
  hidden,
}: {
  assets: ContributionRow[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const income = weekIncome(assets, hidden);
  return (
    <Card labelledBy="proventos-semana">
      <CardHeader
        id="proventos-semana"
        title="Proventos na semana"
        action={{ label: "Ver proventos", href: "/proventos" }}
      />
      {income.items.length === 0 ? (
        <p className="text-muted text-sm">Nenhum provento caiu nos últimos 7 dias.</p>
      ) : (
        <>
          <p className="font-display text-2xl font-semibold tabular-nums">
            {formatMoney(income.total, currency, hidden)}
          </p>
          <ul className="divide-line flex flex-col divide-y text-sm">
            {income.items.map((item) => (
              <li key={item.ticker} className="flex items-baseline justify-between gap-3 py-2">
                <span className="font-semibold">{item.ticker}</span>
                <span className="tabular-nums">{formatMoney(item.amount, currency, hidden)}</span>
              </li>
            ))}
          </ul>
        </>
      )}
    </Card>
  );
}

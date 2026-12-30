"use client";

import { type MoneyChoice, useMoneyView } from "@/components/use-money-view";
import { ClassFilter } from "@/components/class-filter";
import { MoneyFilter } from "@/components/currency-switch";
import { useCallback, useMemo, useState } from "react";

import { QuotesInvite } from "@/components/quotes-invite";
import { EmptyScreen, SignedMoney } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { useConcentrationLimits } from "@/components/use-concentration-limits";
import { useResource } from "@/components/use-resource";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { type ClassKey, classKey, classNameOf, heldClasses } from "@/lib/class-key";
import { monthlyGainsIn } from "@/lib/both-currencies";
import { portfolioInReais } from "@/lib/in-reais";
import { analysisScope } from "@/lib/analysis-scope";
import { sumMoney } from "@/lib/decimal";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";
import { count, pick } from "@/lib/plural";

import { ReturnsCard } from "@/components/returns-card";
import { PortfolioComposition } from "@/components/portfolio-composition";
import { ConcentrationCard } from "@/components/concentration-card";
import { RebalanceCard } from "@/components/rebalance-card";
import { InstitutionCard } from "@/components/institution-card";
import { DollarGainCard } from "@/components/dollar-gain-card";
import { MarketDropCard } from "@/components/market-drop-card";
import { DollarExposureCard } from "@/components/dollar-exposure-card";
import { SimulatorCard } from "@/components/simulator-card";
import { EvolutionCard } from "@/components/value-evolution-card";
import { AdvisorDownload } from "./advisor-download";

import { CostCard } from "./cost-card";
import { DistributionCard } from "./distribution-card";
import { OpportunitiesCard } from "./opportunities-card";
import { RankingsCard } from "./rankings-card";
import { RecommendationsCard } from "./recommendations-card";
import { ResultSourcesCard } from "./result-sources-card";
import { MonthsCard } from "./months-card";
import { RiskCard } from "./risk-card";
import { RiskReturnCard } from "./risk-return-card";
import { SnapshotCard } from "./snapshot-card";
import { usePriceRanges } from "./use-price-ranges";
import { DEFAULT_PERIOD, type Period } from "@/lib/price-range";

import { WatchlistCard } from "./watchlist-card";
import { TILE } from "@/components/ui";

const SELECT =
  "border-line bg-bg focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2";

/** As abas da Análise (cada uma é uma página: `/analise`, `/analise/oportunidades`...). */
export type AnalysisTab = "desempenho" | "oportunidades" | "risco" | "simulador";

const INTRO: Record<AnalysisTab, string> = {
  desempenho: "Como a carteira evoluiu, quanto rendeu contra o CDI e quem mais pesa no resultado.",
  oportunidades:
    "Quem está barato pelo seu preço médio e preço teto, o que comprar para voltar às metas e a sua lista de acompanhamento.",
  risco:
    "Onde o dinheiro está concentrado: por ativo, classe, instituição, dólar, setor e gestora.",
  simulador: "Quanto a carteira pode valer com aportes, retorno e inflação que você escolher.",
};

/** A classe escolhida filtra só estas abas; Risco e Simulador olham a carteira toda. */
const CLASS_FILTER: readonly AnalysisTab[] = ["desempenho", "oportunidades"];

/** Moeda e classe escolhidas valem para as outras abas enquanto a aba do navegador viver. */
function useTabFilter<T extends string>(key: string, initial: T) {
  // Lido no primeiro render: o HTML pré-gerado mostra o esqueleto (sem carteira), então a
  // escolha salva não muda nada do que foi gerado no servidor.
  const [value, setValue] = useState<T>(() =>
    typeof window === "undefined"
      ? initial
      : ((window.sessionStorage.getItem(key) as T | null) ?? initial),
  );
  const save = useCallback(
    (next: T) => {
      setValue(next);
      window.sessionStorage.setItem(key, next);
    },
    [key],
  );
  return [value, save] as const;
}

/** Tela para decidir o próximo aporte, em abas: desempenho, oportunidades, risco e simulador. */
export function AnalysisView({ tab }: { tab: AnalysisTab }) {
  const { data, hidden, offline, quotes, status } = usePortfolio();
  const limits = useConcentrationLimits();
  // Moedas com posição ou com vendas (quem vendeu tudo ainda vê a evolução).
  const currencies = useMemo(
    () =>
      [
        ...new Set([
          ...(data?.positions ?? []).map((p) => p.currency),
          ...(data?.realized ?? []).map((s) => s.currency),
        ]),
      ] as CurrencyCode[],
    [data],
  );
  const view = useMoneyView(currencies, useTabFilter<MoneyChoice>("analise:moeda", "ALL"));
  const [assetClass, setAssetClass] = useTabFilter<ClassKey>("analise:classe", "all");
  const [search, setSearch] = useTabFilter<string>("analise:busca", "");
  const [periodText, setPeriod] = useTabFilter<`${Period}`>("analise:periodo", `${DEFAULT_PERIOD}`);
  const period = Number(periodText) as Period;
  const loadWatch = useCallback(() => api.getWatchlist(quotes), [quotes]);
  const watch = useResource(loadWatch);
  const ranges = usePriceRanges(
    data?.positions.length && !view.all ? view.currency : null,
    quotes && tab === "oportunidades",
  );
  const wantsMonths = quotes && tab === "desempenho" && Boolean(data?.positions.length);
  const { currency: monthsCurrency, rate: monthsRate } = view;
  const loadMonths = useCallback(
    () => (wantsMonths ? monthlyGainsIn(monthsCurrency, monthsRate, 12) : Promise.resolve(null)),
    [wantsMonths, monthsCurrency, monthsRate],
  );
  const months = useScopedResource(loadMonths, `${monthsCurrency} ${monthsRate} ${wantsMonths}`);
  const prices = ranges.state.kind === "ready" ? ranges.state.data.items : [];
  const watchChanged = async () => {
    await watch.reload();
    // O ativo novo da lista ainda não tem gráfico: chega depois, sem segurar o formulário.
    void ranges.reload();
  };
  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? <AnalysisSkeleton /> : <EmptyAnalysis tab={tab} />;
  }
  if (data.positions.length === 0 && data.realized.length === 0) {
    // Sem carteira ainda: o convite para importar e a lista de quem só quer acompanhar.
    return (
      <div className="flex flex-col gap-6">
        <h1 className="sr-only">Análise</h1>
        {tab === "simulador" ? (
          // Simular não depende da bolsa: parte do que já existe (renda fixa) ou do zero.
          <>
            <p className="text-muted text-sm">{INTRO.simulador}</p>
            <SimulatorCard
              startingPoint={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
              hidden={hidden}
            />
          </>
        ) : (
          <EmptyAnalysis tab={tab} />
        )}
        {tab === "oportunidades" && (
          <WatchlistCard
            state={watch.state}
            reload={watchChanged}
            prices={prices}
            period={period}
            currency={null}
            hidden={hidden}
          />
        )}
      </div>
    );
  }

  const { all, currency, rate } = view;
  const only = all ? null : currency;
  // "Tudo": os totais usam a carteira já somada em reais; as listas, cada ativo na sua moeda.
  const shown = rate === null ? data : portfolioInReais(data, rate);
  const inCurrency = shown.positions.filter((p) => p.currency === currency);
  const classes = heldClasses(data.positions, data.custom_classes, only);
  const filtersClass = CLASS_FILTER.includes(tab);
  const selected = filtersClass ? (classes.find((c) => classKey(c) === assetClass) ?? null) : null;
  const selectedKey = selected && classKey(selected);
  const watchItems = watch.state.kind === "ready" ? watch.state.data.items : [];
  // A classe e a busca por ativo recortam as listas; só a classe chega aos gráficos.
  const scope = analysisScope(data.positions, watchItems, {
    currency: only,
    assetClass: selectedKey,
    search: filtersClass ? search : "",
  });
  const positions = scope.positions;
  const listed = new Set(positions.map((p) => p.ticker));
  const amounts = inCurrency.filter((p) => listed.has(p.ticker));
  const clearFilters = () => {
    setAssetClass("all");
    setSearch("");
  };
  const summary = shown.summary.find((s) => s.currency === currency);
  const usdNetWorth = data.summary.find((s) => s.currency === "USD")?.net_worth;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        {/* Cede espaço ao filtro de moeda, que assim fica sempre à direita e em cima da nota dele. */}
        <div className="min-w-0 flex-1 basis-72">
          <h1 className="sr-only">Análise</h1>
          <p className="text-muted text-sm">{INTRO[tab]}</p>
        </div>
        <MoneyFilter view={view} align="end" />
        <div className="flex w-full items-center gap-2 sm:gap-3">
          {filtersClass && (
            <input
              type="search"
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Buscar"
              aria-label="Buscar ativo por código ou nome"
              className={`${SELECT} w-0 min-w-0 flex-1 sm:w-40 sm:flex-none`}
            />
          )}
          {filtersClass && (
            <ClassFilter classes={classes} value={selectedKey} onChange={setAssetClass} compact />
          )}
          <AdvisorDownload portfolio={data} watch={watchItems} currency={only} />
        </div>
      </div>

      {!quotes && tab !== "simulador" && (
        <QuotesInvite
          tone="warn"
          reason="Ligue as cotações para ver valor de mercado, oportunidades e o histórico de preços."
        />
      )}

      {(selected || scope.searching) && (
        <p className="text-muted -mt-3 flex flex-wrap items-center gap-x-3 text-xs">
          <span>
            Mostrando só{" "}
            {[
              selected ? classNameOf(selected) : null,
              scope.searching ? `“${search.trim()}”` : null,
            ]
              .filter(Boolean)
              .join(" com ")}
            .{" "}
            {scope.searching
              ? "A busca vale para os totais, rankings e listas; os gráficos seguem só a classe, e Risco e Simulador mostram a carteira toda."
              : "O filtro vale para Desempenho e Oportunidades; Risco e Simulador mostram a carteira toda."}
          </span>
          <button
            type="button"
            onClick={clearFilters}
            className="text-brand focus-visible:outline-brand rounded font-semibold underline focus-visible:outline-2"
          >
            Limpar filtros
          </button>
        </p>
      )}

      {tab === "desempenho" && (
        <>
          {scope.nothingFound ? (
            <NothingFound search={search} onClear={clearFilters} />
          ) : (
            <Totals
              positions={amounts}
              currency={currency}
              hidden={hidden}
              quotes={quotes}
              allIncome={
                selected === null && !scope.searching ? summary?.income_received : undefined
              }
            />
          )}
          <EvolutionCard
            currency={currency}
            rate={rate}
            assetClass={selected}
            yearTable
            hidden={hidden}
            quotes={quotes}
          />
          <ResultSourcesCard
            currency={currency}
            rate={rate}
            assetClass={selectedKey}
            hidden={hidden}
            quotes={quotes}
          />
          <MonthsCard
            months={months}
            assetClass={selectedKey}
            currency={currency}
            hidden={hidden}
            quotes={quotes}
          />
          <SnapshotCard
            currency={currency}
            rate={rate}
            assetClass={selectedKey}
            hidden={hidden}
            quotes={quotes}
          />
          <ReturnsCard
            currency={currency}
            combined={all}
            assetClass={selected}
            onOnlyReais={() => view.choose("BRL")}
          />
          <DollarGainCard positions={data.positions} hidden={hidden} />
          {summary && (
            <PortfolioComposition
              positions={inCurrency}
              summary={summary}
              currency={currency}
              hidden={hidden}
              custom={data?.custom_classes}
              months={months.state.kind === "ready" ? months.state.data?.months : undefined}
            />
          )}
          {!scope.nothingFound && (
            <RankingsCard positions={amounts} hidden={hidden} quotes={quotes} />
          )}
          <CostCard data={shown} currency={currency} hidden={hidden} />
        </>
      )}

      {tab === "oportunidades" && (
        <>
          {scope.nothingFound ? (
            <NothingFound search={search} onClear={clearFilters} />
          ) : (
            <div className="grid items-stretch gap-6 lg:grid-cols-2">
              <Stretch>
                <OpportunitiesCard
                  positions={positions}
                  watch={scope.watch}
                  currency={only}
                  hidden={hidden}
                  quotes={quotes}
                  limits={limits}
                  ranges={ranges}
                  period={period}
                  onPeriod={(days) => setPeriod(`${days}`)}
                />
              </Stretch>
              <Stretch>
                <RecommendationsCard
                  positions={scope.inClass}
                  classes={data.classes}
                  hidden={hidden}
                  quotes={quotes}
                  limits={limits}
                  only={scope.searching ? new Set(positions.map((p) => p.ticker)) : undefined}
                />
              </Stretch>
            </div>
          )}
          <WatchlistCard
            state={watch.state}
            reload={watchChanged}
            prices={prices}
            period={period}
            currency={only}
            hidden={hidden}
          />
        </>
      )}

      {tab === "risco" && (
        <>
          <RiskCard currency={currency} combined={all} />
          <RiskReturnCard
            positions={inCurrency}
            custom={data.custom_classes}
            currency={currency}
            combined={all}
          />
          <ConcentrationCard
            positions={shown.positions}
            classes={shown.classes}
            targetClasses={all ? data.classes : undefined}
            currency={currency}
            hidden={hidden}
          />
          <RebalanceCard classes={data.classes} currency={only} hidden={hidden} />
          {currency === "BRL" && <MarketDropCard summary={data.summary} hidden={hidden} />}
          {currency === "BRL" && usdNetWorth && (
            <DollarExposureCard
              brl={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
              usd={usdNetWorth}
              hidden={hidden}
            />
          )}
          {currency === "BRL" && <InstitutionCard holdings={data.holdings} hidden={hidden} />}
          <DistributionCard
            positions={shown.positions}
            holdings={shown.holdings}
            classSlices={shown.classes}
            tickerTargets={all ? [] : data.ticker_targets}
            custom={data.custom_classes}
            currency={currency}
            combined={all}
            hidden={hidden}
          />
        </>
      )}

      {tab === "simulador" &&
        (currency === "BRL" ? (
          <SimulatorCard
            // O ponto de partida acompanha o filtro.
            key={view.value}
            startingPoint={summary?.net_worth ?? "0.00"}
            hidden={hidden}
          />
        ) : (
          <p className="bg-surface text-muted rounded-2xl p-5 text-sm sm:p-6">
            O simulador faz a conta em reais. Escolha Tudo ou Reais no filtro acima para simular.
          </p>
        ))}

      <p className="text-muted text-xs">
        Informação de apoio para as suas decisões, a partir dos seus lançamentos e critérios (metas
        e preço teto). Não é recomendação de investimento de consultor registrado na CVM.
      </p>
    </div>
  );
}

const EMPTY_TITLE: Record<AnalysisTab, string> = {
  desempenho: "Veja se a carteira ganha do CDI",
  oportunidades: "Veja o que está abaixo do seu preço teto",
  risco: "Veja onde o dinheiro está concentrado",
  simulador: "Simule quanto a carteira pode valer",
};

function EmptyAnalysis({ tab }: { tab: AnalysisTab }) {
  return (
    <EmptyScreen title={EMPTY_TITLE[tab]}>
      {INTRO[tab]} A análise começa com o extrato da B3 ou com a primeira compra lançada.
    </EmptyScreen>
  );
}

/** Busca sem resultado: nem a carteira nem a lista de acompanhamento têm o ativo. */
function NothingFound({ search, onClear }: { search: string; onClear: () => void }) {
  return (
    <div role="status" className="bg-surface flex flex-wrap items-center gap-3 rounded-2xl p-5">
      <p className="text-muted text-sm">
        Nenhum ativo da carteira nem do acompanhamento casa com “{search.trim()}”.
      </p>
      <button
        type="button"
        onClick={onClear}
        className="border-line focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm font-semibold focus-visible:outline-2"
      >
        Limpar filtros
      </button>
    </div>
  );
}

function Totals({
  positions,
  currency,
  hidden,
  quotes,
  allIncome,
}: {
  positions: Position[];
  currency: CurrencyCode;
  hidden: boolean;
  quotes: boolean;
  /** Sem filtro de classe: todos os proventos da moeda, inclusive de ativos vendidos. */
  allIncome?: string;
}) {
  const invested = sumMoney(positions.map((p) => p.total_cost));
  const current = sumMoney(positions.map((p) => p.market_value ?? p.total_cost));
  const income = allIncome ?? sumMoney(positions.map((p) => p.income_received));
  const returns = positions.flatMap((p) => (p.total_return === null ? [] : [p.total_return]));
  const missing = positions.filter((p) => p.market_value === null).length;
  return (
    <dl className="grid grid-cols-2 gap-3 xl:grid-cols-4">
      <Kpi label="Valor aplicado (custo)" value={formatMoney(invested, currency, hidden)} />
      <Kpi
        label={quotes ? "Valor de mercado" : "Valor atual (pelo custo)"}
        value={formatMoney(current, currency, hidden)}
        hint={
          quotes && missing > 0 ? `${count(missing, "ativo")} sem cotação, pelo custo` : undefined
        }
      />
      <div className={TILE}>
        <dt className="text-muted text-sm">Resultado com proventos</dt>
        <dd className="font-display text-2xl font-semibold tabular-nums">
          {returns.length === 0 ? (
            <span className="text-muted text-sm">precisa das cotações</span>
          ) : (
            <SignedMoney amount={sumMoney(returns)} currency={currency} hidden={hidden} />
          )}
        </dd>
        {returns.length > 0 && missing > 0 && (
          <dd className="text-muted text-xs">
            {count(missing, "ativo")} sem cotação {pick(missing, "fica", "ficam")} de fora
          </dd>
        )}
      </div>
      <Kpi label="Proventos recebidos" value={formatMoney(income, currency, hidden)} />
    </dl>
  );
}

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className={TILE}>
      <dt className="text-muted text-sm">{label}</dt>
      <dd className="font-display text-2xl font-semibold tabular-nums">{value}</dd>
      {hint && <dd className="text-muted text-xs">{hint}</dd>}
    </div>
  );
}

function AnalysisSkeleton() {
  return (
    <div role="status" className="flex flex-col gap-6" aria-busy="true">
      <span className="sr-only">Carregando a análise…</span>
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {[0, 1, 2, 3].map((key) => (
          <div key={key} className="bg-surface h-20 animate-pulse rounded-2xl" />
        ))}
      </div>
      <div className="bg-surface h-72 animate-pulse rounded-2xl" />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="bg-surface h-64 animate-pulse rounded-2xl" />
        <div className="bg-surface h-64 animate-pulse rounded-2xl" />
      </div>
    </div>
  );
}

/** Cartões lado a lado com a mesma altura: estica o filho. */
function Stretch({ children }: { children: React.ReactNode }) {
  return <div className="flex flex-col *:flex-1">{children}</div>;
}

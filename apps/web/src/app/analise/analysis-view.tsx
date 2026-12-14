"use client";

import { useCallback, useMemo, useState } from "react";

import { CurrencySwitch } from "@/components/currency-switch";
import { EmptyPortfolio, SignedMoney } from "@/components/finance";
import { usePortfolio } from "@/components/portfolio-provider";
import { PortfolioUnavailable } from "@/components/service-status";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { AssetClass, Position } from "@/lib/api";
import { CLASS_LABEL, CLASSES_BY_CURRENCY } from "@/lib/classes";
import { sumMoney } from "@/lib/decimal";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney } from "@/lib/format";

import { ReturnsCard } from "@/components/returns-card";
import { PortfolioComposition } from "@/components/portfolio-composition";
import { ConcentrationCard } from "@/components/concentration-card";
import { InstitutionCard } from "@/components/institution-card";
import { DollarExposureCard } from "@/components/dollar-exposure-card";
import { SimulatorCard } from "@/components/simulator-card";
import { EvolutionCard } from "@/components/value-evolution-card";
import { AdvisorDownload } from "./advisor-download";

import { DistributionCard } from "./distribution-card";
import { OpportunitiesCard } from "./opportunities-card";
import { RankingsCard } from "./rankings-card";
import { RecommendationsCard } from "./recommendations-card";
import { ResultSourcesCard } from "./result-sources-card";
import { RiskCard } from "./risk-card";
import { WatchlistCard } from "./watchlist-card";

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
  const { data, hidden, offline, quotes, setQuotes, status } = usePortfolio();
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
  const [chosen, setChosen] = useTabFilter<CurrencyCode>("analise:moeda", "BRL");
  const [assetClass, setAssetClass] = useTabFilter<AssetClass | "all">("analise:classe", "all");
  const loadWatch = useCallback(() => api.getWatchlist(quotes), [quotes]);
  const watch = useResource(loadWatch);
  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    return status.kind === "loading" ? <AnalysisSkeleton /> : <EmptyPortfolio />;
  }
  if (data.positions.length === 0 && data.realized.length === 0) {
    // Sem carteira ainda: o convite para importar e a lista de quem só quer acompanhar.
    return (
      <div className="flex flex-col gap-6">
        <h1 className="sr-only">Análise</h1>
        <EmptyPortfolio />
        <WatchlistCard state={watch.state} reload={watch.reload} currency="BRL" hidden={hidden} />
      </div>
    );
  }

  const currency = currencies.includes(chosen) ? chosen : (currencies[0] ?? "BRL");
  const inCurrency = data.positions.filter((p) => p.currency === currency);
  const classes = CLASSES_BY_CURRENCY[currency].filter((c) =>
    inCurrency.some((p) => p.asset_class === c),
  );
  const filtersClass = CLASS_FILTER.includes(tab);
  const selected =
    filtersClass && assetClass !== "all" && classes.includes(assetClass) ? assetClass : null;
  const positions = selected ? inCurrency.filter((p) => p.asset_class === selected) : inCurrency;
  const summary = data.summary.find((s) => s.currency === currency);
  const usdNetWorth = data.summary.find((s) => s.currency === "USD")?.net_worth;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="sr-only">Análise</h1>
          <p className="text-muted max-w-prose text-sm">{INTRO[tab]}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <CurrencySwitch
            options={currencies}
            value={currency}
            onChange={setChosen}
            tone="surface"
          />
          {filtersClass && (
            <label className="flex items-center gap-2 text-sm">
              <span className="text-muted">Classe</span>
              <select
                value={selected ?? "all"}
                onChange={(event) => setAssetClass(event.target.value as AssetClass | "all")}
                className={SELECT}
              >
                <option value="all">Todas</option>
                {classes.map((c) => (
                  <option key={c} value={c}>
                    {CLASS_LABEL[c]}
                  </option>
                ))}
              </select>
            </label>
          )}
          <AdvisorDownload
            portfolio={data}
            watch={watch.state.kind === "ready" ? watch.state.data.items : []}
            currency={currency}
          />
        </div>
      </div>

      {!quotes && tab !== "simulador" && (
        <div className="bg-warn-bg text-warn-ink flex flex-wrap items-center justify-between gap-3 rounded-2xl p-4 text-sm">
          <p className="max-w-prose">
            Ligue as cotações para ver valor de mercado, oportunidades e o histórico de preços. Só
            os códigos dos ativos vão para o Yahoo Finance; quantidades e valores ficam aqui, e o
            valor da sua carteira nunca é gravado fora dos seus lançamentos.
          </p>
          <button
            type="button"
            onClick={() => setQuotes(true)}
            disabled={status.kind === "loading"}
            className="bg-brand text-on-brand hover:bg-brand-strong focus-visible:outline-brand rounded-full px-4 py-2 font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 disabled:opacity-60"
          >
            Ligar cotações
          </button>
        </div>
      )}

      {selected && (
        <p className="text-muted -mt-3 text-xs">
          Mostrando só {CLASS_LABEL[selected]}. O filtro vale para Desempenho e Oportunidades; Risco
          e Simulador mostram a carteira toda.
        </p>
      )}

      {tab === "desempenho" && (
        <>
          <Totals
            positions={positions}
            currency={currency}
            hidden={hidden}
            quotes={quotes}
            allIncome={
              selected === null
                ? data.summary.find((s) => s.currency === currency)?.income_received
                : undefined
            }
          />
          <EvolutionCard
            currency={currency}
            assetClass={selected}
            yearTable
            hidden={hidden}
            quotes={quotes}
          />
          <ResultSourcesCard
            currency={currency}
            assetClass={selected}
            hidden={hidden}
            quotes={quotes}
          />
          <ReturnsCard currency={currency} hasDollars={currencies.includes("USD")} />
          {summary && (
            <PortfolioComposition
              positions={inCurrency}
              summary={summary}
              currency={currency}
              hidden={hidden}
            />
          )}
          <RankingsCard positions={positions} hidden={hidden} quotes={quotes} />
        </>
      )}

      {tab === "oportunidades" && (
        <>
          <div className="grid items-stretch gap-6 lg:grid-cols-2">
            <Stretch>
              <OpportunitiesCard
                positions={positions}
                watch={watch.state.kind === "ready" ? watch.state.data.items : []}
                currency={currency}
                hidden={hidden}
                quotes={quotes}
              />
            </Stretch>
            <Stretch>
              <RecommendationsCard
                positions={positions}
                classes={data.classes}
                hidden={hidden}
                quotes={quotes}
              />
            </Stretch>
          </div>
          <WatchlistCard
            state={watch.state}
            reload={watch.reload}
            currency={currency}
            hidden={hidden}
          />
        </>
      )}

      {tab === "risco" && (
        <>
          <RiskCard currency={currency} />
          <ConcentrationCard
            positions={data.positions}
            classes={data.classes}
            currency={currency}
            hidden={hidden}
          />
          {currency === "BRL" && usdNetWorth && (
            <DollarExposureCard
              brl={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
              usd={usdNetWorth}
              hidden={hidden}
            />
          )}
          {currency === "BRL" && <InstitutionCard holdings={data.holdings} hidden={hidden} />}
          <DistributionCard
            positions={data.positions}
            holdings={data.holdings}
            currency={currency}
            hidden={hidden}
          />
        </>
      )}

      {tab === "simulador" &&
        (currency === "BRL" ? (
          <SimulatorCard
            startingPoint={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
            hidden={hidden}
          />
        ) : (
          <p className="bg-surface text-muted rounded-2xl p-5 text-sm">
            O simulador usa a carteira em reais. Escolha BRL acima para simular.
          </p>
        ))}

      <p className="text-muted max-w-prose text-xs">
        Informação de apoio para as suas decisões, a partir dos seus lançamentos e critérios (metas
        e preço teto). Não é recomendação de investimento de consultor registrado na CVM.
      </p>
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
      <Kpi label="Valor aplicado" value={formatMoney(invested, currency, hidden)} />
      <Kpi
        label={quotes ? "Valor de mercado" : "Valor atual (pelo custo)"}
        value={formatMoney(current, currency, hidden)}
        hint={quotes && missing > 0 ? `${missing} ativo(s) sem cotação, pelo custo` : undefined}
      />
      <div className="bg-surface flex flex-col gap-1 rounded-2xl p-4 sm:p-5">
        <dt className="text-muted text-sm">Resultado com proventos</dt>
        <dd className="font-display text-2xl font-semibold tabular-nums">
          {returns.length === 0 ? (
            <span className="text-muted text-sm">precisa das cotações</span>
          ) : (
            <SignedMoney amount={sumMoney(returns)} currency={currency} hidden={hidden} />
          )}
        </dd>
        {returns.length > 0 && missing > 0 && (
          <dd className="text-muted text-xs">{missing} ativo(s) sem cotação ficam de fora</dd>
        )}
      </div>
      <Kpi label="Proventos recebidos" value={formatMoney(income, currency, hidden)} />
    </dl>
  );
}

function Kpi({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="bg-surface flex flex-col gap-1 rounded-2xl p-4 sm:p-5">
      <dt className="text-muted text-sm">{label}</dt>
      <dd className="font-display text-2xl font-semibold tabular-nums">{value}</dd>
      {hint && <dd className="text-muted text-xs">{hint}</dd>}
    </div>
  );
}

function AnalysisSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-busy="true" aria-label="Carregando a análise">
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

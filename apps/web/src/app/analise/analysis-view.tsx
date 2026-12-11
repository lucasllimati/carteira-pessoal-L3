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
import { analysisSections } from "@/lib/analysis";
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
import { WatchlistCard } from "./watchlist-card";

const SELECT =
  "border-line bg-bg focus-visible:outline-brand rounded-full border px-3 py-1.5 text-sm focus-visible:outline-2";

/** Tela para decidir o próximo aporte: evolução, oportunidades, recomendação e rankings. */
export function AnalysisView() {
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
  const [chosen, setChosen] = useState<CurrencyCode>("BRL");
  const [assetClass, setAssetClass] = useState<AssetClass | "all">("all");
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
  const selected = assetClass !== "all" && classes.includes(assetClass) ? assetClass : null;
  const positions = selected ? inCurrency.filter((p) => p.asset_class === selected) : inCurrency;
  const summary = data.summary.find((s) => s.currency === currency);
  const usdNetWorth = data.summary.find((s) => s.currency === "USD")?.net_worth;

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="sr-only">Análise</h1>
          <p className="text-muted max-w-prose text-sm">
            Para decidir o próximo aporte: como a carteira evoluiu, quem está barato pelo seu preço
            médio e preço teto, e o que falta para as metas.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <CurrencySwitch
            options={currencies}
            value={currency}
            onChange={setChosen}
            tone="surface"
          />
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
          <AdvisorDownload
            portfolio={data}
            watch={watch.state.kind === "ready" ? watch.state.data.items : []}
            currency={currency}
          />
        </div>
      </div>

      {!quotes && (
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

      <nav aria-label="Nesta página" className="flex flex-col gap-2">
        <ul className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1 text-sm">
          {analysisSections({
            composition: Boolean(summary),
            brl: currency === "BRL",
            dollars: currency === "BRL" && Boolean(usdNetWorth),
          }).map((section) => (
            <li key={section.id} className="shrink-0">
              <a
                href={`#${section.id}`}
                className="border-line hover:bg-mist focus-visible:outline-brand inline-flex min-h-11 items-center rounded-full border px-3.5 font-medium focus-visible:outline-2"
              >
                {section.label}
              </a>
            </li>
          ))}
        </ul>
        {selected && (
          <p className="text-muted text-xs">
            O filtro de {CLASS_LABEL[selected]} vale para o resumo, a evolução, as oportunidades, o
            rebalanceamento e os rankings. Composição, concentração e distribuição mostram a
            carteira toda.
          </p>
        )}
      </nav>

      <Anchor id="resumo">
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
      </Anchor>
      <Anchor id="evolucao">
        <EvolutionCard currency={currency} assetClass={selected} hidden={hidden} quotes={quotes} />
      </Anchor>
      <Anchor id="rentabilidade">
        <ReturnsCard currency={currency} hasDollars={currencies.includes("USD")} />
      </Anchor>
      {summary && (
        <Anchor id="composicao">
          <PortfolioComposition
            positions={inCurrency}
            summary={summary}
            currency={currency}
            hidden={hidden}
          />
        </Anchor>
      )}
      {currency === "BRL" && (
        <Anchor id="simulador">
          <SimulatorCard
            startingPoint={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
            hidden={hidden}
          />
        </Anchor>
      )}
      {currency === "BRL" && usdNetWorth && (
        <DollarExposureCard
          brl={data.summary.find((s) => s.currency === "BRL")?.net_worth ?? "0.00"}
          usd={usdNetWorth}
          hidden={hidden}
        />
      )}
      {currency === "BRL" && (
        <Anchor id="instituicoes">
          <InstitutionCard holdings={data.holdings} hidden={hidden} />
        </Anchor>
      )}
      <ConcentrationCard
        positions={data.positions}
        classes={data.classes}
        currency={currency}
        hidden={hidden}
      />
      <div className="grid items-stretch gap-6 lg:grid-cols-2">
        <Anchor id="oportunidades">
          <OpportunitiesCard
            positions={positions}
            watch={watch.state.kind === "ready" ? watch.state.data.items : []}
            currency={currency}
            hidden={hidden}
            quotes={quotes}
          />
        </Anchor>
        <Anchor id="rebalancear">
          <RecommendationsCard positions={positions} hidden={hidden} quotes={quotes} />
        </Anchor>
      </div>
      <Anchor id="distribuicao">
        <DistributionCard
          positions={data.positions}
          holdings={data.holdings}
          currency={currency}
          hidden={hidden}
        />
      </Anchor>
      <Anchor id="rankings">
        <RankingsCard positions={positions} hidden={hidden} quotes={quotes} />
      </Anchor>
      <Anchor id="acompanhar">
        <WatchlistCard
          state={watch.state}
          reload={watch.reload}
          currency={currency}
          hidden={hidden}
        />
      </Anchor>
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

/** Alvo de um link do índice "Nesta página" (a margem deixa o cabeçalho fixo de fora). */
function Anchor({ id, children }: { id: string; children: React.ReactNode }) {
  return (
    <div id={id} className="flex scroll-mt-24 flex-col *:flex-1">
      {children}
    </div>
  );
}

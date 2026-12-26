"use client";

import { useCallback, useState } from "react";

import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { useResource } from "@/components/use-resource";
import { useScopedResource } from "@/components/use-scoped-resource";
import * as api from "@/lib/api";
import { reportYears } from "@/lib/annual-report";
import { contributionsIn } from "@/lib/both-currencies";
import { type ClassKey, classNameOf } from "@/lib/class-key";
import {
  barWidth,
  contributionSummary,
  gainAbove,
  type ContributionRow,
} from "@/lib/result-sources";
import type { CurrencyCode } from "@/lib/format";
import { formatDate } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { CARD } from "@/components/ui";

const ALL = "tudo";

const loadHistory = () => api.getHistory();

/**
 * De onde veio o resultado (plano 2026-12-11, 8.3): o ganho do período (valorização,
 * resultado das vendas e proventos) por classe e os ativos que mais puxaram para cima e
 * para baixo. Ano a ano ou desde o começo; segue a moeda e o filtro de classe da Análise.
 * Precisa das cotações. "Ocultar valores" esconde também o tamanho das barras.
 */
export function ResultSourcesCard({
  currency,
  rate = null,
  assetClass,
  hidden,
  quotes,
}: {
  currency: CurrencyCode;
  /** Em "Tudo", a cotação que soma os dólares em reais. */
  rate?: string | null;
  assetClass: ClassKey | null;
  hidden: boolean;
  quotes: boolean;
}) {
  const today = todayIso();
  const history = useResource(loadHistory);
  // Anos com movimento nesta moeda e o de hoje, do mais recente.
  const years = reportYears(
    history.state.kind === "ready"
      ? history.state.data.filter((f) => rate !== null || f.currency === currency)
      : [],
    today,
  );
  const [period, setPeriod] = useState<string>(today.slice(0, 4));
  const year = period === ALL ? null : Number(period);
  const load = useCallback(
    () => (quotes ? contributionsIn(currency, rate, year, true) : Promise.resolve(null)),
    [currency, rate, year, quotes],
  );
  const { state, reload } = useScopedResource(load, `${currency} ${rate} ${year} ${quotes}`);

  return (
    <section aria-labelledby="contribuicao" className={`${CARD} min-w-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="contribuicao" className="font-display text-lg font-semibold">
            De onde veio o resultado
          </h2>
          <p className="text-muted max-w-prose text-sm">
            Ganho de cada ativo no período: valorização, resultado das vendas e proventos. Só o que
            está na bolsa, pelos fechamentos de cada data.
          </p>
        </div>
        <label className="flex items-center gap-2 text-sm">
          <span className="text-muted">Período</span>
          <select
            value={period}
            onChange={(event) => setPeriod(event.target.value)}
            className="border-line bg-surface rounded-full border px-3 py-1.5"
          >
            {years.map((y, index) => (
              <option key={y} value={y}>
                {index === 0 ? `${y} (até hoje)` : y}
              </option>
            ))}
            <option value={ALL}>Desde o começo</option>
          </select>
        </label>
      </div>

      {!quotes ? (
        <p className="bg-mist rounded-xl p-4 text-sm">
          Ligue as cotações para ver quanto cada ativo ganhou ou perdeu no período.
        </p>
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} className="bg-mist" />
      ) : state.kind !== "ready" || state.data === null ? (
        <div role="status" className="bg-mist h-40 animate-pulse rounded-xl">
          <span className="sr-only">Calculando o resultado de cada ativo…</span>
        </div>
      ) : (
        <ResultBreakdown
          assets={state.data.assets}
          assetClass={assetClass}
          currency={currency}
          hidden={hidden}
          since={state.data.start}
        />
      )}
    </section>
  );
}

/** Total, classes e quem mais puxou (também no Resumo da semana). */
export function ResultBreakdown({
  assets,
  assetClass,
  currency,
  hidden,
  since,
}: {
  assets: ContributionRow[];
  assetClass: ClassKey | null;
  currency: CurrencyCode;
  hidden: boolean;
  since: string | null;
}) {
  const summary = contributionSummary(assets, assetClass, hidden);
  const above = gainAbove(assets, assetClass);
  const signed = (amount: string) => (
    <SignedMoney
      amount={amount}
      currency={currency}
      hidden={hidden}
      gainLabel="ganho"
      lossLabel="perda"
    />
  );
  if (summary.up.length === 0 && summary.down.length === 0) {
    return <p className="text-muted text-sm">Nenhum ativo ganhou ou perdeu no período.</p>;
  }
  return (
    <>
      <p className="flex flex-wrap items-baseline gap-x-2 text-sm">
        <span className="text-muted">
          Resultado {since ? `desde ${formatDate(since)}` : "desde o começo"}
        </span>
        <span className="text-xl">{signed(summary.total)}</span>
      </p>
      {above && (
        <div className="text-sm">
          <dl className="flex flex-wrap gap-x-6 gap-y-1">
            {above.cdi !== null && (
              <div className="flex gap-2">
                <dt className="text-muted">Além do CDI</dt>
                <dd>{signed(above.cdi)}</dd>
              </div>
            )}
            {above.ipca !== null && (
              <div className="flex gap-2">
                <dt className="text-muted">Além da inflação</dt>
                <dd>{signed(above.ipca)}</dd>
              </div>
            )}
          </dl>
          <p className="text-muted mt-1 max-w-prose text-xs">
            O ganho menos o que o mesmo dinheiro, nos mesmos dias, renderia no CDI ou no IPCA
            {above.partial && ". Só os ativos em reais com a comparação"}.
          </p>
        </div>
      )}

      {assetClass === null && summary.byClass.length > 1 && (
        <div className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">Por classe</h3>
          <ul className="flex flex-col gap-2">
            {summary.byClass.map((row) => (
              <li
                key={row.assetClass}
                className="grid grid-cols-[minmax(0,8rem)_1fr_auto] items-center gap-3 text-sm"
              >
                <span className="truncate">{row.name}</span>
                <span aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
                  {!hidden && (
                    <span
                      className={`block h-full rounded-full ${row.gain.startsWith("-") ? "bg-loss" : "bg-gain"}`}
                      style={{ width: `${barWidth(row.gain, summary.byClass)}%` }}
                    />
                  )}
                </span>
                <span className="text-right whitespace-nowrap">{signed(row.gain)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      {hidden ? (
        <p className="text-muted text-sm">Mostre os valores para ver quem puxou o resultado.</p>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2">
          <Movers
            title="Puxaram para cima"
            rows={summary.up}
            more={summary.moreUp}
            signed={signed}
            empty="Nenhum ativo ganhou no período."
          />
          <Movers
            title="Puxaram para baixo"
            rows={summary.down}
            more={summary.moreDown}
            signed={signed}
            empty="Nenhum ativo perdeu no período."
          />
        </div>
      )}
    </>
  );
}

function Movers({
  title,
  rows,
  more,
  signed,
  empty,
}: {
  title: string;
  rows: ContributionRow[];
  more: number;
  signed: (amount: string) => React.ReactNode;
  empty: string;
}) {
  return (
    <div className="bg-mist flex min-w-0 flex-col gap-2 rounded-xl p-4">
      <h3 className="text-sm font-semibold">{title}</h3>
      {rows.length === 0 ? (
        <p className="text-muted text-sm">{empty}</p>
      ) : (
        <ol className="flex flex-col gap-1.5">
          {rows.map((row) => (
            <li key={row.ticker} className="flex items-baseline justify-between gap-3 text-sm">
              <span className="min-w-0 truncate">
                <span className="font-semibold">{row.ticker}</span>{" "}
                <span className="text-muted text-xs">{classNameOf(row)}</span>
              </span>
              <span className="text-right whitespace-nowrap">
                {signed(row.gain)}
                {row.above_cdi != null && (
                  <span className="text-muted block text-xs">
                    além do CDI: {signed(row.above_cdi)}
                  </span>
                )}
              </span>
            </li>
          ))}
        </ol>
      )}
      {more > 0 && (
        <p className="text-muted text-xs">
          e mais {more} {more === 1 ? "ativo" : "ativos"}
        </p>
      )}
    </div>
  );
}

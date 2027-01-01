"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { EmptyScreen, SignedPercent } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { PortfolioUnavailable } from "@/components/service-status";
import { BTN_LINK, BTN_PRIMARY, CARD, CARD_TITLE, FIELD, LABEL } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import { useScopedResource } from "@/components/use-scoped-resource";
import { WatchModal } from "@/components/watch-form";
import * as api from "@/lib/api";
import { formatClose } from "@/lib/format";
import { type Followed, followedAssets } from "@/lib/technicals";

import { AlertsCard } from "./alerts-card";
import { TechnicalCard } from "./technical-card";

const keyOf = (asset: Followed) => `${asset.ticker}:${asset.currency}`;

/** O gráfico de um ativo da carteira ou acompanhado, e os alertas de preço de todos. */
export function ChartView() {
  const { data, hidden, offline, quotes, status } = usePortfolio();
  const params = useSearchParams();
  const router = useRouter();
  const watch = useResource(useCallback(() => api.getWatchlist(quotes), [quotes]));
  const alerts = useResource(useCallback(() => api.getPriceAlerts(quotes), [quotes]));
  const [days, setDays] = useState<api.TechnicalDays>(365);
  const [adding, setAdding] = useState(false);

  const assets = followedAssets(
    data?.positions ?? [],
    watch.state.kind === "ready" ? watch.state.data.items : [],
  );
  const asked = params.get("ativo")?.toUpperCase();
  const asset =
    assets.find((item) => keyOf(item) === asked) ??
    assets.find((item) => item.ticker === asked) ??
    assets[0];
  const load = useCallback(
    () =>
      asset && quotes
        ? api.getPriceChart(asset.ticker, asset.currency, days)
        : Promise.resolve(null),
    // O objeto muda a cada desenho; o código e a moeda, não.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [asset?.ticker, asset?.currency, days, quotes],
  );
  const chart = useScopedResource(load, `${asset ? keyOf(asset) : ""} ${days} ${quotes}`);

  if (!data && offline) return <PortfolioUnavailable />;
  if (
    (!data && status.kind === "loading") ||
    (watch.state.kind === "loading" && assets.length === 0)
  )
    return <Pulse label="Lendo os seus ativos…" className="bg-mist h-96 rounded-2xl" />;

  const choose = (key: string) =>
    router.replace(`/analise/grafico?${new URLSearchParams({ ativo: key }).toString()}`, {
      scroll: false,
    });
  const modal = (
    <WatchModal
      open={adding}
      currency={null}
      editing={null}
      onClose={() => setAdding(false)}
      onSaved={watch.reload}
    />
  );
  if (!asset)
    return (
      <>
        <h1 className="sr-only">Gráfico</h1>
        <EmptyScreen title="Nenhum ativo para mostrar">
          Acompanhe um ativo para ver o preço, as médias e criar alertas.
          <button
            type="button"
            onClick={() => setAdding(true)}
            className={`${BTN_PRIMARY} mt-3 block`}
          >
            Acompanhar um ativo
          </button>
        </EmptyScreen>
        {modal}
      </>
    );

  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Gráfico</h1>
      {!quotes && (
        <QuotesInvite tone="warn" reason="Ligue as cotações para ver o gráfico e os alertas." />
      )}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-[15rem_minmax(0,1fr)]">
        <section aria-labelledby="ativos" className={`${CARD} min-w-0`}>
          <div className="flex items-center justify-between gap-2">
            <h2 id="ativos" className={CARD_TITLE}>
              Ativos
            </h2>
            <button type="button" onClick={() => setAdding(true)} className={BTN_LINK}>
              Acompanhar
            </button>
          </div>
          <label className={`${LABEL} lg:hidden`}>
            Mostrar
            <select
              value={keyOf(asset)}
              onChange={(event) => choose(event.target.value)}
              className={FIELD}
            >
              {assets.map((item) => (
                <option key={keyOf(item)} value={keyOf(item)}>
                  {item.ticker}
                  {item.owned ? "" : " (acompanhando)"}
                </option>
              ))}
            </select>
          </label>
          <ul
            tabIndex={0}
            aria-label="Escolher o ativo"
            className="focus-visible:outline-brand -mx-2 hidden max-h-[36rem] overflow-y-auto rounded-md focus-visible:outline-2 lg:block"
          >
            {assets.map((item) => (
              <li key={keyOf(item)}>
                <button
                  type="button"
                  aria-pressed={keyOf(item) === keyOf(asset)}
                  onClick={() => choose(keyOf(item))}
                  className={`focus-visible:outline-brand flex min-h-11 w-full items-center justify-between gap-2 rounded-lg px-2 py-1 text-left text-sm focus-visible:outline-2 ${
                    keyOf(item) === keyOf(asset) ? "bg-mist" : "hover:bg-mist/60"
                  }`}
                >
                  <span>
                    <span className="block font-semibold">{item.ticker}</span>
                    {!item.owned && <span className="text-muted block text-xs">acompanhando</span>}
                  </span>
                  {item.price !== null && (
                    <span className="text-right text-xs tabular-nums">
                      <span className="block">{formatClose(item.price, item.currency)}</span>
                      {item.dayChange !== null && <SignedPercent value={item.dayChange} />}
                    </span>
                  )}
                </button>
              </li>
            ))}
          </ul>
        </section>
        <div className="flex min-w-0 flex-col gap-6">
          {quotes && (
            <TechnicalCard
              asset={asset}
              state={chart.state}
              reload={chart.reload}
              days={days}
              onDays={setDays}
              alerts={alerts.state.kind === "ready" ? alerts.state.data : []}
              hidden={hidden}
            />
          )}
          {alerts.state.kind === "error" ? (
            <LoadError message={alerts.state.message} onRetry={alerts.reload} />
          ) : (
            <AlertsCard
              key={keyOf(asset)}
              asset={asset}
              alerts={alerts.state.kind === "ready" ? alerts.state.data : []}
              reload={alerts.reload}
            />
          )}
        </div>
      </div>
      {modal}
    </div>
  );
}

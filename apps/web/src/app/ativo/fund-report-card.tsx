"use client";

import { useCallback, useState } from "react";

import { Pulse } from "@/components/card";
import { StatRow, type Stat } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { BTN_SECONDARY, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { formatPerUnit, formatShare } from "@/lib/format";
import { formatPriceToBook, priceToBook, priceToBookNote, reportMonth } from "@/lib/fund-report";
import { count } from "@/lib/plural";

import { FundHistoryBody } from "./fund-history";

/**
 * O que o fundo imobiliário declarou à CVM: valor patrimonial da cota, P/VP com o preço de
 * hoje, vacância e cotistas. Dado público: não usa a quantidade da pessoa.
 */
export function FundReportCard({
  ticker,
  price,
  quotes,
}: {
  ticker: string;
  price: string | null;
  quotes: boolean;
}) {
  const load = useCallback(() => api.getFundReports([ticker]), [ticker]);
  const { state, reload } = useResource(load);
  return (
    <section aria-labelledby="dados-do-fundo" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="dados-do-fundo" className={CARD_TITLE}>
          Dados do fundo
        </h2>
        <p className={SUBTITLE}>
          Do informe que o próprio fundo entrega à CVM. Não é recomendação de compra ou venda.
        </p>
      </div>
      {state.kind === "loading" ? (
        <Pulse label="Lendo os informes da CVM…" className="bg-mist h-20 rounded-xl" />
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} />
      ) : (
        <>
          <FundReportBody ticker={ticker} report={state.data.items[0] ?? null} price={price} />
          {state.data.items.length > 0 && <MarketPlace ticker={ticker} />}
          {state.data.items.length > 0 && <History ticker={ticker} quotes={quotes} />}
        </>
      )}
    </section>
  );
}

/** O tamanho do fundo entre todos os FIIs; sem a resposta, a linha só não aparece. */
function MarketPlace({ ticker }: { ticker: string }) {
  const load = useCallback(() => api.getFundPlaces(ticker), [ticker]);
  const { state } = useResource(load);
  return state.kind === "ready" ? <MarketPlaceText places={state.data} /> : null;
}

export function MarketPlaceText({ places }: { places: api.FundPlaces }) {
  const parts = [
    places.net_worth && `${places.net_worth.place}º em patrimônio`,
    places.holders && `${places.holders.place}º em cotistas`,
  ].filter(Boolean);
  const total = places.net_worth?.total ?? places.holders?.total;
  if (parts.length === 0) return null;
  return (
    <p className="text-sm">
      Entre os {total} FIIs do mercado com informe: <strong>{parts.join(" e ")}</strong>. É tamanho,
      não qualidade.
    </p>
  );
}

/** Só no clique: a primeira vez do dia baixa seis anos de informes da CVM. */
function History({ ticker, quotes }: { ticker: string; quotes: boolean }) {
  const [asked, setAsked] = useState(false);
  if (asked) return <LoadedHistory ticker={ticker} quotes={quotes} />;
  return (
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" onClick={() => setAsked(true)} className={BTN_SECONDARY}>
        Ver histórico mês a mês
      </button>
      <p className="text-muted text-sm">
        {quotes
          ? "Valor patrimonial da CVM e preço do Yahoo; só o código do fundo sai daqui."
          : "Só o valor patrimonial: ligue as cotações para ver também o P/VP."}
      </p>
    </div>
  );
}

function LoadedHistory({ ticker, quotes }: { ticker: string; quotes: boolean }) {
  const load = useCallback(() => api.getFundHistory(ticker, quotes), [ticker, quotes]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading") {
    return (
      <Pulse label="Lendo os informes dos últimos anos…" className="bg-mist h-64 rounded-xl" />
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <FundHistoryBody data={state.data} />;
}

export function FundReportBody({
  ticker,
  report,
  price,
}: {
  ticker: string;
  report: api.FundReport | null;
  price: string | null;
}) {
  if (report === null) {
    return (
      <p className="text-sm">
        A CVM não tem o informe de {ticker} como fundo imobiliário. Fiagros e recibos de subscrição
        não aparecem nele.
      </p>
    );
  }
  const pvp = priceToBook(price, report.book_value);
  const { vacancy } = report;
  const stats: Stat[] = [
    {
      label: "P/VP",
      value: pvp === null ? "—" : formatPriceToBook(pvp),
      note:
        pvp !== null
          ? priceToBookNote(pvp)
          : price === null
            ? "Ligue as cotações para ver"
            : "O preço e o informe não parecem da mesma cota (houve desdobramento?)",
    },
    {
      label: "Valor patrimonial por cota",
      value: formatPerUnit(report.book_value, "BRL", false),
      note: `Informe de ${reportMonth(report.reference)}`,
    },
    {
      label: "Vacância",
      value: vacancy === null || vacancy.doubtful ? "—" : formatShare(vacancy.percent),
      note:
        vacancy === null
          ? "Sem imóvel pronto para renda no informe, ou sem o dado"
          : vacancy.doubtful
            ? `O fundo declarou ${formatShare(vacancy.percent)}, que pode ser a ocupação. Confira no relatório dele`
            : `Área vaga em ${count(vacancy.buildings, "imóvel", "imóveis")}, ${reportMonth(vacancy.reference)}`,
    },
    {
      label: "Cotistas",
      value: report.holders === null ? "—" : new Intl.NumberFormat("pt-BR").format(report.holders),
    },
  ];
  return <StatRow stats={stats} />;
}

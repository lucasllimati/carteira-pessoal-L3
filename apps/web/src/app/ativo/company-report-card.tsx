"use client";

import { useCallback } from "react";

import { Pulse } from "@/components/card";
import { StatRow, type Stat } from "@/components/charts/stat-row";
import { LoadError } from "@/components/load-error";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { balanceDay, changeAfter, multiplesOf } from "@/lib/company-report";
import { formatPerUnit, formatShare, isNegative } from "@/lib/format";
import { formatPriceToBook, priceToBookNote } from "@/lib/fund-report";

import { CompanyHistory } from "./company-history";

/**
 * O balanço que a empresa entregou à CVM, por ação: P/L e P/VP com o preço de hoje, lucro de 12
 * meses e patrimônio. Dado público: não usa a quantidade da pessoa.
 */
export function CompanyReportCard({ ticker, price }: { ticker: string; price: string | null }) {
  const load = useCallback(
    () => Promise.all([api.getCompanyReports([ticker]), api.listCorporateEvents()]),
    [ticker],
  );
  const { state, reload } = useResource(load);
  return (
    <section aria-labelledby="balanco" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="balanco" className={CARD_TITLE}>
          Balanço da empresa
        </h2>
        <p className={SUBTITLE}>
          Do balanço que a própria empresa entrega à CVM. Não é recomendação de compra ou venda.
        </p>
      </div>
      {state.kind === "loading" ? (
        <Pulse label="Lendo os balanços da CVM…" className="bg-mist h-20 rounded-xl" />
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} />
      ) : (
        <CompanyReportBody
          ticker={ticker}
          report={state.data[0].items[0] ?? null}
          price={price}
          events={state.data[1]}
        />
      )}
      {state.kind === "ready" && <CompanyHistory ticker={ticker} />}
    </section>
  );
}

export function CompanyReportBody({
  ticker,
  report,
  price,
  events,
}: {
  ticker: string;
  report: api.CompanyReport | null;
  price: string | null;
  events: api.CorporateEventItem[];
}) {
  if (report === null) {
    return (
      <p className="text-sm">
        Sem número confiável para {ticker}: a CVM não tem o balanço, ou a quantidade de ações não
        confere com o lucro por ação que a empresa declarou.
      </p>
    );
  }
  const found = multiplesOf(price, report, changeAfter(events, report));
  const loss = report.profit !== null && isNegative(report.profit);
  const compared = found.priceToBook !== null || found.priceToEarnings !== null;
  const stats: Stat[] = [
    {
      label: "P/L",
      value: found.priceToEarnings === null ? "—" : formatPriceToBook(found.priceToEarnings),
      note:
        found.priceToEarnings !== null
          ? "Anos desse lucro que o preço paga"
          : loss
            ? "Prejuízo em 12 meses"
            : (found.note ?? "Sem o lucro de 12 meses"),
    },
    {
      label: "P/VP",
      value: found.priceToBook === null ? "—" : formatPriceToBook(found.priceToBook),
      note:
        found.priceToBook !== null
          ? priceToBookNote(found.priceToBook)
          : isNegative(report.book_value)
            ? "Patrimônio negativo: deve mais do que tem"
            : (found.note ?? undefined),
    },
    {
      label: "Lucro por ação em 12 meses",
      value: report.profit === null ? "—" : formatPerUnit(report.profit, "BRL", false),
      note:
        found.returnOnEquity === null
          ? undefined
          : `${formatShare(found.returnOnEquity.toFixed(2))} do patrimônio (ROE)`,
    },
    {
      label: "Patrimônio por ação",
      value: formatPerUnit(report.book_value, "BRL", false),
      note: `No ${balanceDay(report)}`,
    },
  ];
  return (
    <>
      <StatRow stats={stats} />
      {compared && found.note && <p className="text-muted text-sm">{found.note}.</p>}
    </>
  );
}

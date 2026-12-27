"use client";

import { useCallback, useMemo } from "react";

import { Pulse } from "@/components/card";
import { EmptyScreen } from "@/components/finance";
import { FundAlertsCard } from "@/components/fund-alerts-card";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { ReturnsCard } from "@/components/returns-card";
import { PortfolioUnavailable } from "@/components/service-status";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import { SideBySide, SideBySidePulse } from "@/components/side-by-side";
import { TableDownload } from "@/components/table-download";
import { FUND_TABLE_COLUMNS } from "@/lib/screen-tables";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { formatMoney, formatPercent, formatShare, toChartNumber } from "@/lib/format";
import { FUND_COLUMNS, type FundColumn, type FundRow, fundRows, sortFunds } from "@/lib/fund-panel";
import { formatPriceToBook, fundTickers, reportMonth } from "@/lib/fund-report";

const FUNDS = { asset_class: "fiis" as const, custom_class: null };
const MAX_AVERAGES = 60;
const NONE = "—";
const holders = new Intl.NumberFormat("pt-BR");

/** Todos os FIIs da pessoa lado a lado, e só eles contra o IFIX. */
export function FundsView() {
  const { data, hidden, offline, quotes, status } = usePortfolio();
  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    if (status.kind === "loading")
      return <Pulse label="Lendo a carteira…" className="bg-mist h-64 rounded-2xl" />;
  }
  const funds = (data?.positions ?? []).filter((p) => p.asset_class === "fiis");
  if (funds.length === 0) {
    return (
      <EmptyScreen title="Compare os seus fundos imobiliários">
        Quando você tiver FIIs na carteira, eles aparecem aqui lado a lado: P/VP, rendimento,
        vacância e a rentabilidade contra o IFIX.
      </EmptyScreen>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">FIIs</h1>
      <p className="text-muted max-w-prose text-sm">
        Os seus fundos imobiliários lado a lado, com o que cada um declarou à CVM, e só eles contra
        o IFIX.
      </p>
      {!quotes && (
        <QuotesInvite
          tone="warn"
          reason="Ligue as cotações para ver o P/VP, o rendimento e a rentabilidade."
        />
      )}
      <FundAlertsCard funds={funds} />
      <FundsCard funds={funds} quotes={quotes} hidden={hidden} />
      <ReturnsCard currency="BRL" assetClass={FUNDS} />
    </div>
  );
}

function FundsCard({
  funds,
  quotes,
  hidden,
}: {
  funds: Position[];
  quotes: boolean;
  hidden: boolean;
}) {
  const asked = fundTickers(funds).join(",");
  const loadReports = useCallback(() => api.getFundReports(asked.split(",")), [asked]);
  const loadAverages = useCallback(
    () => api.getFundAverages(asked.split(",").slice(0, MAX_AVERAGES), quotes),
    [asked, quotes],
  );
  const reports = useResource(loadReports);
  const averages = useResource(loadAverages);
  const rows = useMemo(
    () =>
      fundRows(
        funds,
        reports.state.kind === "ready" ? reports.state.data.items : [],
        averages.state.kind === "ready" ? averages.state.data.items : [],
      ),
    [funds, reports.state, averages.state],
  );
  return (
    <section aria-labelledby="painel-fiis" className={`${CARD} min-w-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="painel-fiis" className={CARD_TITLE}>
            Lado a lado
          </h2>
          <p className={SUBTITLE}>
            Ordene pela coluna que quiser. Não é recomendação de compra ou venda.
          </p>
        </div>
        {reports.state.kind === "ready" && averages.state.kind !== "loading" && (
          <TableDownload
            hidden={hidden}
            screen="fiis"
            what="os fundos"
            columns={FUND_TABLE_COLUMNS}
            rows={rows}
          />
        )}
      </div>
      {reports.state.kind === "loading" ? (
        <SideBySidePulse
          label="Lendo os informes da CVM…"
          rows={funds.length}
          columns={FUND_COLUMNS.length}
        />
      ) : reports.state.kind === "error" ? (
        <LoadError message={reports.state.message} onRetry={reports.reload} />
      ) : (
        <>
          <FundsTable rows={rows} hidden={hidden} />
          {averages.state.kind === "loading" && (
            <p role="status" className="text-muted text-sm">
              Calculando as médias desde 2021. A primeira vez do dia demora mais.
            </p>
          )}
          {averages.state.kind === "error" && (
            <LoadError message={averages.state.message} onRetry={averages.reload} />
          )}
        </>
      )}
    </section>
  );
}

const average = (row: FundRow) => {
  const value = row.average?.average_price_to_book ?? null;
  return value === null ? NONE : formatPriceToBook(toChartNumber(value));
};

function cell(row: FundRow, key: FundColumn, hidden: boolean): string {
  const { position: p, report } = row;
  switch (key) {
    case "value":
      return formatMoney(p.market_value ?? p.total_cost, p.currency, hidden);
    case "ratio":
      return row.ratio === null ? NONE : formatPriceToBook(row.ratio);
    case "average":
      return average(row);
    case "yield":
      return row.yieldPct === null ? NONE : formatShare(row.yieldPct.toFixed(2));
    case "vacancy":
      return row.vacancy === null ? NONE : formatShare(row.vacancy.toFixed(2));
    case "holders":
      return report?.holders == null ? NONE : holders.format(report.holders);
    case "book":
      return row.average?.book_change_12m == null
        ? NONE
        : formatPercent(row.average.book_change_12m);
    default:
      return p.ticker;
  }
}

export function FundsTable({ rows, hidden }: { rows: FundRow[]; hidden: boolean }) {
  const missing = rows.filter((row) => row.report === null).map((row) => row.position.ticker);
  const doubtful = rows
    .filter((row) => row.report?.vacancy?.doubtful)
    .map((row) => row.position.ticker);
  const latest = rows
    .map((row) => row.report?.reference ?? "")
    .sort()
    .at(-1);
  return (
    <>
      <SideBySide
        label="Seus FIIs"
        labelledBy="painel-fiis"
        columns={FUND_COLUMNS}
        rows={rows}
        cell={(row, key) => cell(row, key, hidden)}
        order={sortFunds}
      />
      <div className="text-muted flex max-w-prose flex-col gap-1 text-xs">
        {latest && <p>Informe mais recente: {reportMonth(latest)}.</p>}
        <p>
          O rendimento usa o que cada cota pagou de recorrente em 12 meses, pelos seus proventos. Um
          P/VP abaixo da média pode ter um bom motivo: olhe a vacância e o relatório do fundo.
        </p>
        {doubtful.length > 0 && (
          <p>
            Vacância em branco em {doubtful.join(", ")}: o número declarado parece ser a ocupação.
          </p>
        )}
        {missing.length > 0 && (
          <p>A CVM não tem o informe de {missing.join(", ")} (Fiagro ou recibo de subscrição).</p>
        )}
      </div>
    </>
  );
}

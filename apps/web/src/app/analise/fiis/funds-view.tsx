"use client";

import { useCallback, useMemo, useState } from "react";

import { AssetLink } from "@/components/asset-link";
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
        <Pulse label="Lendo os informes da CVM…" className="bg-mist h-48 rounded-xl" />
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
  const [sort, setSort] = useState<{ key: FundColumn; descending: boolean }>({
    key: "value",
    descending: true,
  });
  const sorted = sortFunds(rows, sort.key, sort.descending);
  const pick = (key: FundColumn) =>
    setSort({ key, descending: sort.key === key ? !sort.descending : key !== "ticker" });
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
      <div className="flex flex-col gap-3 md:hidden">
        <label className="text-muted flex items-center gap-2 text-sm">
          Ordenar por
          <select
            value={sort.key}
            onChange={(event) => pick(event.target.value as FundColumn)}
            className="border-line bg-bg text-ink focus-visible:outline-brand min-h-11 min-w-0 rounded-full border px-3 text-sm focus-visible:outline-2"
          >
            {FUND_COLUMNS.map((column) => (
              <option key={column.key} value={column.key}>
                {column.label}
              </option>
            ))}
          </select>
        </label>
        <ul aria-label="Seus FIIs" className="divide-line divide-y">
          {sorted.map((row) => (
            <li key={row.position.ticker} className="flex flex-col gap-2 py-4">
              <div className="flex justify-between gap-3 font-semibold">
                <AssetLink ticker={row.position.ticker} />
                <span className="tabular-nums">{cell(row, "value", hidden)}</span>
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                {FUND_COLUMNS.slice(2).map((column) => (
                  <div key={column.key}>
                    <dt className="text-muted text-xs">{column.label}</dt>
                    <dd className="tabular-nums">{cell(row, column.key, hidden)}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
      </div>
      <div
        role="region"
        aria-label="Seus FIIs lado a lado (role para os lados)"
        tabIndex={0}
        className="focus-visible:outline-brand relative hidden overflow-x-auto rounded-lg focus-visible:outline-2 md:block"
      >
        <table aria-labelledby="painel-fiis" className="w-full text-sm">
          <thead className="text-muted border-line border-b">
            <tr>
              {FUND_COLUMNS.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  aria-sort={
                    sort.key !== column.key
                      ? undefined
                      : sort.descending
                        ? "descending"
                        : "ascending"
                  }
                  className={`px-2 py-2 font-medium first:pl-0 last:pr-0 ${column.key === "ticker" ? "text-left" : "text-right"}`}
                >
                  <button
                    type="button"
                    title={column.hint}
                    onClick={() => pick(column.key)}
                    className={`focus-visible:outline-brand hover:text-ink min-h-6 rounded-sm focus-visible:outline-2 ${sort.key === column.key ? "text-ink font-semibold" : ""}`}
                  >
                    {column.label}
                    <span aria-hidden="true">
                      {sort.key !== column.key ? "" : sort.descending ? " ↓" : " ↑"}
                    </span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {sorted.map((row) => (
              <tr key={row.position.ticker}>
                <th scope="row" className="py-3 pr-2 text-left font-semibold">
                  <AssetLink ticker={row.position.ticker} />
                </th>
                {FUND_COLUMNS.slice(1).map((column) => (
                  <td
                    key={column.key}
                    className="px-2 py-3 text-right whitespace-nowrap tabular-nums last:pr-0"
                  >
                    {cell(row, column.key, hidden)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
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

"use client";

import { useCallback, useMemo } from "react";

import { Pulse } from "@/components/card";
import { EmptyScreen } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import { usePortfolio } from "@/components/portfolio-provider";
import { QuotesInvite } from "@/components/quotes-invite";
import { ReturnsCard } from "@/components/returns-card";
import { PortfolioUnavailable } from "@/components/service-status";
import { SideBySide, SideBySidePulse } from "@/components/side-by-side";
import { TableDownload } from "@/components/table-download";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { Position } from "@/lib/api";
import { balanceDay, stockTickers } from "@/lib/company-report";
import { formatMoney, formatShare } from "@/lib/format";
import { formatPriceToBook } from "@/lib/fund-report";
import { STOCK_TABLE_COLUMNS } from "@/lib/screen-tables";
import { sortRows } from "@/lib/sort-rows";
import {
  STOCK_COLUMNS,
  type StockColumn,
  stockNumber,
  type StockRow,
  stockRows,
} from "@/lib/stock-panel";

const STOCKS = { asset_class: "acoes" as const, custom_class: null };
const NONE = "—";

/** As ações da pessoa lado a lado, e só elas contra os índices. */
export function StocksView() {
  const { data, hidden, offline, quotes, status } = usePortfolio();
  if (!data) {
    if (offline) return <PortfolioUnavailable />;
    if (status.kind === "loading")
      return <Pulse label="Lendo a carteira…" className="bg-mist h-64 rounded-2xl" />;
  }
  const stocks = (data?.positions ?? []).filter((p) => p.asset_class === "acoes");
  if (stocks.length === 0) {
    return (
      <EmptyScreen title="Compare as suas ações">
        Quando você tiver ações na carteira, elas aparecem aqui lado a lado: P/L, P/VP, lucro sobre
        o patrimônio e proventos.
      </EmptyScreen>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      <h1 className="sr-only">Ações</h1>
      <p className="text-muted max-w-prose text-sm">
        As suas ações lado a lado, com o lucro e o patrimônio do balanço que cada empresa entregou à
        CVM.
      </p>
      {!quotes && (
        <QuotesInvite
          tone="warn"
          reason="Ligue as cotações para ver o P/L, o P/VP e a rentabilidade."
        />
      )}
      <StocksCard stocks={stocks} hidden={hidden} />
      <ReturnsCard currency="BRL" assetClass={STOCKS} />
    </div>
  );
}

function StocksCard({ stocks, hidden }: { stocks: Position[]; hidden: boolean }) {
  const asked = stockTickers(stocks).join(",");
  const load = useCallback(
    () => Promise.all([api.getCompanyReports(asked.split(",")), api.listCorporateEvents()]),
    [asked],
  );
  const { state, reload } = useResource(load);
  const rows = useMemo(
    () => (state.kind === "ready" ? stockRows(stocks, state.data[0].items, state.data[1]) : []),
    [stocks, state],
  );
  return (
    <section aria-labelledby="painel-acoes" className={`${CARD} min-w-0`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 id="painel-acoes" className={CARD_TITLE}>
            Lado a lado
          </h2>
          <p className={SUBTITLE}>
            Ordene pela coluna que quiser. Não é recomendação de compra ou venda.
          </p>
        </div>
        <TableDownload
          hidden={hidden}
          screen="acoes"
          what="as ações"
          columns={STOCK_TABLE_COLUMNS}
          rows={rows}
        />
      </div>
      {state.kind === "loading" ? (
        <SideBySidePulse
          label="Lendo os balanços da CVM…"
          rows={stocks.length}
          columns={STOCK_COLUMNS.length}
        />
      ) : state.kind === "error" ? (
        <LoadError message={state.message} onRetry={reload} />
      ) : (
        <StocksTable rows={rows} hidden={hidden} />
      )}
    </section>
  );
}

function cell(row: StockRow, key: StockColumn, hidden: boolean): string {
  if (key === "ticker") return row.position.ticker;
  if (key === "value") {
    const { market_value: value, total_cost: cost, currency } = row.position;
    return formatMoney(value ?? cost, currency, hidden);
  }
  const value = stockNumber(row, key);
  if (value === null) return NONE;
  return key === "earnings" || key === "book"
    ? formatPriceToBook(value)
    : formatShare(value.toFixed(2));
}

export function StocksTable({ rows, hidden }: { rows: StockRow[]; hidden: boolean }) {
  const names = (match: (row: StockRow) => boolean) =>
    rows
      .filter(match)
      .map((row) => row.position.ticker)
      .join(", ");
  const missing = names((row) => row.report === null);
  const losses = names((row) => Number(row.report?.profit ?? 0) < 0);
  const noted = rows.filter((row) => row.position.market_price !== null && row.multiples?.note);
  const newest = rows
    .flatMap((row) => row.report ?? [])
    .reduce<api.CompanyReport | null>(
      (best, each) => (best === null || each.reference > best.reference ? each : best),
      null,
    );
  return (
    <>
      <SideBySide
        label="Suas ações"
        labelledBy="painel-acoes"
        columns={STOCK_COLUMNS}
        rows={rows}
        cell={(row, key) => cell(row, key, hidden)}
        order={(all, key, descending) =>
          sortRows(all, key === "ticker" ? null : (row) => stockNumber(row, key), descending)
        }
      />
      <div className="text-muted flex max-w-prose flex-col gap-1 text-xs">
        {newest && (
          <p>
            Lucro dos últimos 12 meses e patrimônio pelo {balanceDay(newest)}, o mais novo da lista.
            P/L é quantos anos desse lucro o preço paga.
          </p>
        )}
        {losses && <p>Sem P/L por ter prejuízo em 12 meses: {losses}.</p>}
        {noted.map((row) => (
          <p key={row.position.ticker}>
            {row.position.ticker}: {row.multiples?.note}.
          </p>
        ))}
        {missing && (
          <p>
            Sem balanço na CVM, ou com a quantidade de ações que não confere com o lucro por ação
            declarado: {missing}.
          </p>
        )}
      </div>
    </>
  );
}

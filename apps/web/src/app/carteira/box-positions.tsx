"use client";

import Link from "next/link";
import { useState } from "react";

import { AssetLink } from "@/components/asset-link";
import { AssetName } from "@/components/asset-name";
import { SignedMoney, SignedPercent } from "@/components/finance";
import { Sparkline } from "@/components/sparkline";
import { BTN_LINK } from "@/components/ui";
import type { Position, WatchItem } from "@/lib/api";
import {
  type BoxRow,
  type BoxSort,
  type ClassBox,
  COLUMN_HINT,
  COLUMN_LABEL,
  columnLabel,
  weightLabel,
  type ColumnKey,
  DEFAULT_SORT,
  QUOTE_COLUMNS,
  brokersText,
  nextSort,
  sortRows,
  trendChange,
  yieldOver,
} from "@/lib/class-boxes";
import type { CurrencyCode } from "@/lib/format";
import { formatMoney, formatQuantity, formatShare } from "@/lib/format";
import { formatPriceToBook, priceToBook, priceToBookNote } from "@/lib/fund-report";
import { periodLabel } from "@/lib/price-trend";

import { CostPending, Dash } from "./shared";
import { WATCHED_COLUMNS, WatchedCard, WatchedRow } from "./watched-rows";

// Mais estreitas que as das outras tabelas: aqui são dezessete colunas.
const th = "px-3 py-3 font-medium whitespace-nowrap first:pl-4 last:pr-4";
const td = "px-3 py-3 text-right tabular-nums whitespace-nowrap";

const COLUMNS: ColumnKey[] = [
  "ticker",
  "quantity",
  "average",
  "price",
  "trend",
  "result",
  "total_return",
  "value",
  "cost",
  "income",
  "yield",
  "yield_on_cost",
  "class_weight",
  "weight",
  "target",
  "buy",
  "broker",
];

type CellProps = {
  row: BoxRow;
  days: number;
  showMarket: boolean;
  hidden: boolean;
  onPrice: (position: Position) => void;
  /** Valor patrimonial por cota dos FIIs, pelo código. */
  bookValues: ReadonlyMap<string, string>;
};

/** Os ativos da caixa: cartões no celular, tabela com cabeçalhos que ordenam a partir de `md`. */
export function BoxPositions({
  box,
  currency,
  days,
  showMarket,
  hidden,
  onPrice,
  bookValues,
  watchedLoading = false,
  onEditWatched,
  full = true,
}: Omit<CellProps, "row"> & {
  box: ClassBox;
  watchedLoading?: boolean;
  onEditWatched: (item: WatchItem) => void;
  currency: CurrencyCode;
  /** No celular: cartões completos ou uma linha por ativo, que abre no toque. */
  full?: boolean;
}) {
  const [sort, setSort] = useState<BoxSort>(DEFAULT_SORT);
  // Numa classe só de acompanhados, as colunas de quem tem o ativo ficariam todas vazias.
  const columns = COLUMNS.filter(
    (key) =>
      (showMarket || !QUOTE_COLUMNS.has(key)) && (box.rows.length > 0 || WATCHED_COLUMNS.has(key)),
  );
  const rows = sortRows(box.rows, sort, days);
  const { name } = box;
  return (
    <>
      <div className="flex flex-col gap-2 px-4 pb-4 md:hidden">
        {rows.length > 1 && (
          <label className="text-muted flex items-center gap-2 text-sm">
            Ordenar por
            <select
              value={sort.key}
              onChange={(event) =>
                setSort(
                  nextSort({ key: "ticker", descending: true }, event.target.value as ColumnKey),
                )
              }
              aria-label={`Ordenar ${name} por`}
              className="border-line bg-bg text-ink focus-visible:outline-brand min-h-11 rounded-full border px-3 text-sm focus-visible:outline-2"
            >
              {columns.map((key) => (
                <option key={key} value={key}>
                  {columnLabel(key, currency)}
                </option>
              ))}
            </select>
          </label>
        )}
        <ul aria-label={name} className="divide-line divide-y">
          {rows.map((row) => (
            <PositionCard
              key={row.position.ticker}
              row={row}
              days={days}
              showMarket={showMarket}
              hidden={hidden}
              onPrice={onPrice}
              bookValues={bookValues}
              full={full}
            />
          ))}
          {box.watched.map((asset) => (
            <WatchedCard
              key={asset.item.ticker}
              asset={asset}
              days={days}
              loading={watchedLoading}
              showMarket={showMarket}
              bookValues={bookValues}
              onEdit={onEditWatched}
            />
          ))}
        </ul>
      </div>
      <div
        role="region"
        aria-label={`Tabela de ${name} (role para o lado para ver todas as colunas)`}
        tabIndex={0}
        className="focus-visible:outline-brand relative hidden overflow-x-auto rounded-b-2xl focus-visible:outline-2 md:block"
      >
        <table aria-labelledby={`caixa-${box.id}`} className="w-full text-sm">
          <thead className="border-line text-muted border-y text-left">
            <tr>
              {columns.map((key) => (
                <th
                  key={key}
                  scope="col"
                  aria-sort={
                    sort.key !== key ? undefined : sort.descending ? "descending" : "ascending"
                  }
                  className={`${key === "ticker" ? `${th} bg-surface sticky left-0 z-10` : th} ${
                    key === "ticker" || key === "broker" ? "" : "text-right"
                  }`}
                >
                  <button
                    type="button"
                    title={COLUMN_HINT[key]}
                    onClick={() => setSort(nextSort(sort, key))}
                    className={`focus-visible:outline-brand hover:text-ink min-h-6 rounded-sm focus-visible:outline-2 ${
                      sort.key === key ? "text-ink font-semibold" : ""
                    }`}
                  >
                    {key === "trend" ? periodLabel(days) : columnLabel(key, currency)}
                    <span aria-hidden="true">
                      {sort.key !== key ? "" : sort.descending ? " ↓" : " ↑"}
                    </span>
                  </button>
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {rows.map((row) => (
              <tr key={row.position.ticker} className="group hover:bg-mist/60">
                {columns.map((key) => (
                  <Cell
                    key={key}
                    column={key}
                    row={row}
                    days={days}
                    showMarket={showMarket}
                    hidden={hidden}
                    onPrice={onPrice}
                    bookValues={bookValues}
                  />
                ))}
              </tr>
            ))}
            {box.watched.map((asset) => (
              <WatchedRow
                key={asset.item.ticker}
                columns={columns}
                asset={asset}
                days={days}
                loading={watchedLoading}
                bookValues={bookValues}
                onEdit={onEditWatched}
              />
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** O percentual com o valor em dinheiro logo embaixo. */
function PercentAndMoney({
  pct,
  amount,
  currency,
  hidden,
}: {
  pct: string | null;
  amount: string | null;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  if (amount === null) return <Dash />;
  return (
    <>
      {pct === null ? <Dash /> : <SignedPercent value={pct} hidden={hidden} />}
      <span className="block text-xs">
        <SignedMoney amount={amount} currency={currency} hidden={hidden} />
      </span>
    </>
  );
}

function Price({ position, onPrice }: Pick<CellProps, "onPrice"> & { position: Position }) {
  if (position.market_price === null) {
    return <span className="text-muted">sem cotação</span>;
  }
  return (
    <button
      type="button"
      onClick={() => onPrice(position)}
      title="Ver a variação em 7, 30, 60, 90 dias e 12 meses"
      className="focus-visible:outline-brand decoration-line hover:decoration-ink rounded-sm text-right underline underline-offset-4 focus-visible:outline-2"
    >
      {formatMoney(position.market_price, position.currency)}
      <span className="sr-only">, ver a variação de {position.ticker} por período</span>
    </button>
  );
}

/** P/VP do FII, embaixo do preço; some sem cotação ou sem informe da CVM. */
function PriceToBook({
  position,
  bookValues,
}: Pick<CellProps, "bookValues"> & { position: Position }) {
  const book = bookValues.get(position.ticker);
  const value = book === undefined ? null : priceToBook(position.market_price, book);
  if (value === null) return null;
  return (
    <span className="text-muted block text-xs" title={priceToBookNote(value)}>
      P/VP {formatPriceToBook(value)}
    </span>
  );
}

function Trend({ row, days }: Pick<CellProps, "row" | "days">) {
  const change = trendChange(row.trend, days);
  if (row.trend === null || (change === null && row.trend.points.length < 2)) return <Dash />;
  return (
    <span className="inline-flex items-center justify-end gap-2">
      <Sparkline
        points={row.trend.points}
        change={change}
        label={`${row.position.ticker} em ${periodLabel(days)}`}
      />
      <span className="min-w-16 text-xs">
        {change === null ? <Dash /> : <SignedPercent value={change} />}
      </span>
    </span>
  );
}

function Yield({
  position,
  price,
  hidden,
}: Pick<CellProps, "hidden"> & { position: Position; price: string | null }) {
  const value = yieldOver(position, price);
  return value === null ? <Dash /> : <>{formatShare(value, hidden)}</>;
}

function Buy({ row }: Pick<CellProps, "row">) {
  const { kind, reason } = row.buy;
  if (kind === "none") return <span className="text-muted text-xs">{reason}</span>;
  return (
    <>
      <span className={kind === "yes" ? "text-brand font-semibold" : "font-semibold"}>
        {kind === "yes" ? "Sim" : "Não"}
      </span>
      <span className="text-muted block text-xs">{reason}</span>
    </>
  );
}

function Cell({
  column,
  row,
  days,
  hidden,
  onPrice,
  bookValues,
}: CellProps & { column: ColumnKey }) {
  const p = row.position;
  if (column === "ticker") {
    return (
      <th
        scope="row"
        className="bg-surface group-hover:bg-mist sticky left-0 z-10 py-3 pr-3 pl-4 text-left font-semibold"
      >
        <span className="flex items-center gap-2">
          <AssetLink ticker={p.ticker} />
          {p.cost_pending && <CostPending />}
        </span>
        <AssetName name={p.name} ticker={p.ticker} />
      </th>
    );
  }
  if (column === "broker") {
    return <td className="py-3 pr-4 pl-3 whitespace-nowrap">{brokersText(p) ?? <Dash />}</td>;
  }
  return <td className={td}>{content()}</td>;

  function content(): React.ReactNode {
    switch (column) {
      case "quantity":
        return formatQuantity(p.quantity, hidden);
      case "average":
        return formatMoney(p.average_cost, p.currency, hidden);
      case "price":
        return (
          <>
            <Price position={p} onPrice={onPrice} />
            {p.day_change_pct !== null && (
              <span className="block text-xs">
                <SignedPercent value={p.day_change_pct} suffix="hoje" />
              </span>
            )}
            <PriceToBook position={p} bookValues={bookValues} />
          </>
        );
      case "trend":
        return <Trend row={row} days={days} />;
      case "result":
        return (
          <PercentAndMoney
            pct={p.unrealized_pct}
            amount={p.unrealized_profit}
            currency={p.currency}
            hidden={hidden}
          />
        );
      case "total_return":
        return (
          <PercentAndMoney
            pct={p.total_return_pct}
            amount={p.total_return}
            currency={p.currency}
            hidden={hidden}
          />
        );
      case "value":
        return (
          <>
            <span className="font-semibold">
              {formatMoney(p.market_value ?? p.total_cost, p.currency, hidden)}
            </span>
            {p.market_value === null && (
              <span className="text-muted block text-xs">pelo custo</span>
            )}
          </>
        );
      case "cost":
        return formatMoney(p.total_cost, p.currency, hidden);
      case "income":
        return formatMoney(p.income_received, p.currency, hidden);
      case "yield":
        return <Yield position={p} price={p.market_price} hidden={hidden} />;
      case "yield_on_cost":
        return <Yield position={p} price={p.average_cost} hidden={hidden} />;
      case "class_weight":
        return formatShare(p.class_weight_pct, hidden);
      case "weight":
        return formatShare(p.weight_pct, hidden);
      case "target":
        return p.target_pct === null ? <Dash /> : formatShare(p.target_pct, hidden);
      case "buy":
        return <Buy row={row} />;
      default:
        return null;
    }
  }
}

/** O ativo no celular: numa linha que abre no toque ou no cartão completo. */
function PositionCard({ full, ...props }: CellProps & { full: boolean }) {
  return full ? <FullCard {...props} /> : <ShortRow {...props} />;
}

/** Uma linha por ativo: código, valor e variação. O toque mostra o resto. */
function ShortRow({ row, days, showMarket, hidden, onPrice, bookValues }: CellProps) {
  const p = row.position;
  const money = (value: string) => formatMoney(value, p.currency, hidden);
  return (
    <li>
      <details>
        <summary className="flex min-h-11 cursor-pointer items-center gap-2 text-sm tabular-nums">
          <span className="font-semibold">{p.ticker}</span>
          {p.cost_pending && <CostPending />}
          <span className="ml-auto font-medium">{money(p.market_value ?? p.total_cost)}</span>
          {showMarket && (
            <span className="w-20 text-right">
              {p.unrealized_pct === null ? (
                <Dash />
              ) : (
                <SignedPercent value={p.unrealized_pct} hidden={hidden} />
              )}
            </span>
          )}
        </summary>
        <div className="flex flex-col gap-3 pb-3 text-sm tabular-nums">
          <div className="flex flex-wrap items-center justify-between gap-x-3">
            <span>
              <AssetName name={p.name} ticker={p.ticker} />
              <span className="text-muted block">
                {formatQuantity(p.quantity, hidden)} a {money(p.average_cost)}
              </span>
            </span>
            <Link href={`/ativo?codigo=${encodeURIComponent(p.ticker)}`} className={BTN_LINK}>
              Tudo de {p.ticker}
            </Link>
          </div>
          {showMarket && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                <Price position={p} onPrice={onPrice} />
                <PriceToBook position={p} bookValues={bookValues} />
              </span>
              <Trend row={row} days={days} />
            </div>
          )}
          <Details row={row} showMarket={showMarket} hidden={hidden} />
        </div>
      </details>
    </li>
  );
}

/** Valor, variação e preço à vista; o resto abre em "Mais". */
function FullCard({ row, days, showMarket, hidden, onPrice, bookValues }: CellProps) {
  const p = row.position;
  const money = (value: string) => formatMoney(value, p.currency, hidden);
  return (
    <li className="flex flex-col gap-1 pt-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <span className="flex flex-wrap items-center gap-2 font-semibold">
            <AssetLink ticker={p.ticker} />
            {p.cost_pending && <CostPending />}
          </span>
          <AssetName name={p.name} ticker={p.ticker} />
        </div>
        <div className="text-right">
          <p className="font-semibold tabular-nums">{money(p.market_value ?? p.total_cost)}</p>
          {showMarket && p.unrealized_pct !== null && p.unrealized_profit !== null && (
            <p className="text-sm tabular-nums">
              <SignedPercent value={p.unrealized_pct} hidden={hidden} />
            </p>
          )}
        </div>
      </div>
      {showMarket && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-sm tabular-nums">
          <span>
            <Price position={p} onPrice={onPrice} />
            <PriceToBook position={p} bookValues={bookValues} />
          </span>
          <Trend row={row} days={days} />
        </div>
      )}
      <details>
        <summary className="text-brand flex min-h-11 cursor-pointer items-center text-sm font-medium">
          Mais<span className="sr-only"> de {p.ticker}</span>
          <span className="text-muted ml-auto font-normal tabular-nums">
            {formatQuantity(p.quantity, hidden)} a {money(p.average_cost)}
          </span>
        </summary>
        <div className="pb-3">
          <Details row={row} showMarket={showMarket} hidden={hidden} />
        </div>
      </details>
    </li>
  );
}

/** Os números que não cabem à vista no celular. */
function Details({ row, showMarket, hidden }: Pick<CellProps, "row" | "showMarket" | "hidden">) {
  const p = row.position;
  const money = (value: string) => formatMoney(value, p.currency, hidden);
  return (
    <dl className="grid grid-cols-2 gap-3 text-sm tabular-nums">
      {showMarket && (
        <>
          <Pair label={COLUMN_LABEL.result}>
            <PercentAndMoney
              pct={p.unrealized_pct}
              amount={p.unrealized_profit}
              currency={p.currency}
              hidden={hidden}
            />
          </Pair>
          <Pair label={COLUMN_LABEL.total_return}>
            <PercentAndMoney
              pct={p.total_return_pct}
              amount={p.total_return}
              currency={p.currency}
              hidden={hidden}
            />
          </Pair>
        </>
      )}
      <Pair label={weightLabel(p.currency)}>{formatShare(p.weight_pct, hidden)}</Pair>
      <Pair label={COLUMN_LABEL.cost}>{money(p.total_cost)}</Pair>
      <Pair label={COLUMN_LABEL.income}>{money(p.income_received)}</Pair>
      <Pair label={COLUMN_LABEL.yield}>
        <Yield position={p} price={p.market_price} hidden={hidden} />
      </Pair>
      <Pair label={COLUMN_LABEL.yield_on_cost}>
        <Yield position={p} price={p.average_cost} hidden={hidden} />
      </Pair>
      <Pair label={COLUMN_LABEL.class_weight}>
        {formatShare(p.class_weight_pct, hidden)}
        {p.target_pct !== null && (
          <span className="text-muted"> · alvo {formatShare(p.target_pct, hidden)}</span>
        )}
      </Pair>
      <Pair label={COLUMN_LABEL.buy}>
        <Buy row={row} />
      </Pair>
      {brokersText(p) !== null && <Pair label={COLUMN_LABEL.broker}>{brokersText(p)}</Pair>}
    </dl>
  );
}

function Pair({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-muted text-xs">{label}</dt>
      <dd>{children}</dd>
    </div>
  );
}

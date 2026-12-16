"use client";

import { useState } from "react";

import { EmptyState } from "@/components/card";
import { StatRow } from "@/components/charts/stat-row";
import { CurrencySwitch } from "@/components/currency-switch";
import { SignedMoney } from "@/components/finance";
import { CARD, SECTION_TITLE } from "@/components/ui";
import type { Sale, YearCosts } from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney, formatPercent, formatQuantity } from "@/lib/format";
import type { SalesGroup, SalesGrouping, SalesTotal } from "@/lib/sales";
import { salesByTicker, salesByYear, salesCurrencies, salesTotal } from "@/lib/sales";

import { CostPending, td, th } from "./shared";

const right = `${th} text-right`;
const REGION =
  "bg-surface focus-visible:outline-brand hidden overflow-x-auto rounded-2xl focus-visible:outline-2 md:block";

const GROUPINGS: { value: SalesGrouping; label: string }[] = [
  { value: "sale", label: "Cada venda" },
  { value: "year", label: "Por ano" },
  { value: "ticker", label: "Por ativo" },
];

const countLabel = (count: number) => `${count} ${count === 1 ? "venda" : "vendas"}`;

/** Vendas feitas e os custos de negociação, uma moeda por vez, com subtotal por ano ou ativo. */
export function SalesSection({
  sales,
  costs,
  hidden,
  initialGrouping = "sale",
}: {
  sales: Sale[];
  costs: YearCosts[];
  hidden: boolean;
  initialGrouping?: SalesGrouping;
}) {
  const [grouping, setGrouping] = useState<SalesGrouping>(initialGrouping);
  const [chosen, setChosen] = useState<CurrencyCode>("BRL");
  const currencies = salesCurrencies(sales, costs);
  const currency = currencies.includes(chosen) ? chosen : (currencies[0] ?? "BRL");
  const shown = sales.filter((sale) => sale.currency === currency);
  const shownCosts = costs.filter((item) => item.currency === currency);
  const total = salesTotal(shown);
  const fees = sumMoney(shownCosts.map((item) => item.amount));

  return (
    <section aria-labelledby="vendas" className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id="vendas" className={`${SECTION_TITLE} flex items-baseline gap-2`}>
          Vendas
          <span className="text-muted font-sans text-sm font-normal">
            {countLabel(shown.length)}
          </span>
        </h2>
        <div className="flex flex-wrap gap-2">
          <CurrencySwitch
            options={currencies}
            value={currency}
            onChange={setChosen}
            tone="surface"
          />
          {shown.length > 0 && <GroupingSwitch value={grouping} onChange={setGrouping} />}
        </div>
      </div>
      {currencies.length > 0 && (
        <div className={CARD}>
          <StatRow
            stats={[
              { label: "Vendido", value: formatMoney(total.proceeds, currency, hidden) },
              {
                label: "Resultado das vendas",
                value: <Result total={total} currency={currency} hidden={hidden} />,
                note: total.pending
                  ? "Incompleto: há venda com custo a informar"
                  : total.pct
                    ? `${formatPercent(total.pct, hidden)} sobre o custo`
                    : undefined,
              },
              {
                label: "Custos de negociação",
                value: formatMoney(fees, currency, hidden),
                note: "Corretagem e taxas de compras e vendas",
              },
            ]}
          />
          <p className="text-muted text-sm">
            Os custos já estão dentro do preço médio e do valor líquido das vendas: não desconte de
            novo. O imposto não entra aqui.
          </p>
        </div>
      )}
      {shown.length === 0 ? (
        <EmptyState action={{ label: "Lançar uma venda", href: "/lancamentos" }}>
          {sales.length === 0
            ? "Nenhuma venda registrada ainda."
            : "Nenhuma venda registrada nesta moeda."}
        </EmptyState>
      ) : grouping === "sale" ? (
        <EachSale sales={shown} hidden={hidden} />
      ) : (
        <Groups
          title={grouping === "year" ? "Ano" : "Ativo"}
          rows={grouping === "year" ? salesByYear(shown, shownCosts) : salesByTicker(shown)}
          total={{ ...total, label: "Total", fees: grouping === "year" ? fees : null }}
          currency={currency}
          hidden={hidden}
        />
      )}
    </section>
  );
}

function GroupingSwitch({
  value,
  onChange,
}: {
  value: SalesGrouping;
  onChange: (grouping: SalesGrouping) => void;
}) {
  return (
    <div
      role="group"
      aria-label="Agrupar as vendas"
      className="bg-mist inline-flex rounded-full p-1 text-sm font-medium"
    >
      {GROUPINGS.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={`focus-visible:outline-brand rounded-full px-3.5 py-1.5 whitespace-nowrap focus-visible:outline-2 focus-visible:outline-offset-2 ${
            option.value === value ? "bg-accent text-on-accent" : "text-muted hover:text-ink"
          }`}
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

/** Sem venda não há resultado: um travessão, não "R$ 0,00 de lucro". */
function Result({
  total,
  currency,
  hidden,
}: {
  total: SalesTotal;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  if (total.count === 0) return <>—</>;
  return <SignedMoney amount={total.profit} currency={currency} hidden={hidden} />;
}

function Groups({
  title,
  rows,
  total,
  currency,
  hidden,
}: {
  title: "Ano" | "Ativo";
  rows: SalesGroup[];
  total: SalesGroup;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  const cells = (row: SalesGroup) => (
    <>
      <th scope="row" className="px-4 py-3.5 text-left font-semibold">
        <span className="flex items-center gap-2">
          {row.label}
          {row.pending && <CostPending />}
        </span>
      </th>
      <td className={td}>{row.count}</td>
      <td className={td}>{row.count ? money(row.proceeds) : "—"}</td>
      <td className={td}>{row.count ? money(row.cost) : "—"}</td>
      <td className={td}>
        <Result total={row} currency={currency} hidden={hidden} />
      </td>
      <td className={td}>{row.pct ? formatPercent(row.pct, hidden) : "—"}</td>
      {row.fees !== null && <td className={td}>{money(row.fees)}</td>}
    </>
  );
  return (
    <>
      <ul className="flex flex-col gap-2 md:hidden">
        {rows.map((row) => (
          <li key={row.label} className="bg-surface rounded-2xl p-4">
            <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
              <span className="flex items-center gap-2 font-semibold">
                {row.label}
                {row.pending && <CostPending />}
              </span>
              <Result total={row} currency={currency} hidden={hidden} />
            </div>
            <p className="text-muted mt-1 text-sm tabular-nums">
              {row.count
                ? `${countLabel(row.count)} por ${money(row.proceeds)}, custo de ${money(row.cost)}${
                    row.pct ? ` (${formatPercent(row.pct, hidden)})` : ""
                  }`
                : "Nenhuma venda"}
            </p>
            {row.fees !== null && (
              <p className="text-muted text-sm tabular-nums">
                Custos de negociação: {money(row.fees)}
              </p>
            )}
          </li>
        ))}
      </ul>
      <div
        role="region"
        aria-label={`Vendas por ${title.toLowerCase()} (role para o lado para ver todas as colunas)`}
        tabIndex={0}
        className={REGION}
      >
        <table className="w-full text-sm">
          <thead className="border-line text-muted border-b text-left">
            <tr>
              <th scope="col" className={th}>
                {title}
              </th>
              <th scope="col" className={right}>
                Vendas
              </th>
              <th scope="col" className={right}>
                Valor líquido
              </th>
              <th scope="col" className={right}>
                Custo
              </th>
              <th scope="col" className={right}>
                Resultado
              </th>
              <th scope="col" className={right}>
                Sobre o custo
              </th>
              {total.fees !== null && (
                <th scope="col" className={right}>
                  Custos de negociação
                </th>
              )}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {rows.map((row) => (
              <tr key={row.label} className="hover:bg-mist/60">
                {cells(row)}
              </tr>
            ))}
          </tbody>
          <tfoot className="border-line border-t font-semibold">
            <tr>{cells(total)}</tr>
          </tfoot>
        </table>
      </div>
    </>
  );
}

function EachSale({ sales, hidden }: { sales: Sale[]; hidden: boolean }) {
  return (
    <>
      <ul className="flex flex-col gap-2 md:hidden">
        {sales.map((s, index) => (
          <li key={`${s.trade_date}-${s.ticker}-${index}`} className="bg-surface rounded-2xl p-4">
            <div className="flex items-baseline justify-between gap-3">
              <span className="flex items-center gap-2 font-semibold">
                {s.ticker}
                {s.cost_pending && <CostPending />}
              </span>
              <SignedMoney amount={s.profit} currency={s.currency} hidden={hidden} />
            </div>
            <p className="text-muted mt-1 text-sm tabular-nums">
              {formatDate(s.trade_date)}: {formatQuantity(s.quantity, hidden)} vendidos por{" "}
              {formatMoney(s.proceeds, s.currency, hidden)}
            </p>
          </li>
        ))}
      </ul>
      <div
        role="region"
        aria-label="Vendas (role para o lado para ver todas as colunas)"
        tabIndex={0}
        className={REGION}
      >
        <table className="w-full text-sm">
          <thead className="border-line text-muted border-b text-left">
            <tr>
              <th scope="col" className={th}>
                Data
              </th>
              <th scope="col" className={th}>
                Ativo
              </th>
              <th scope="col" className={right}>
                Quantidade
              </th>
              <th scope="col" className={right}>
                Valor líquido
              </th>
              <th scope="col" className={right}>
                Custo
              </th>
              <th scope="col" className={right}>
                Resultado
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {sales.map((s, index) => (
              <tr key={`${s.trade_date}-${s.ticker}-${index}`} className="hover:bg-mist/60">
                <td className="px-4 py-3.5 tabular-nums">{formatDate(s.trade_date)}</td>
                <th scope="row" className="px-4 py-3.5 text-left font-semibold">
                  <span className="flex items-center gap-2">
                    {s.ticker}
                    {s.cost_pending && <CostPending />}
                  </span>
                </th>
                <td className={td}>{formatQuantity(s.quantity, hidden)}</td>
                <td className={td}>{formatMoney(s.proceeds, s.currency, hidden)}</td>
                <td className={td}>{formatMoney(s.cost_basis, s.currency, hidden)}</td>
                <td className={td}>
                  <SignedMoney amount={s.profit} currency={s.currency} hidden={hidden} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}

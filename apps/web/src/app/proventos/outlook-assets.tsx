"use client";

import { useState } from "react";

import { SortHead } from "@/components/sort-head";
import { ShowMore } from "@/components/show-more";
import { FIELD, LABEL } from "@/components/ui";
import type { IncomeOutlookMonth } from "@/lib/api";
import {
  type CurrencyCode,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPerUnit,
  formatQuantity,
  formatSignedMoney,
} from "@/lib/format";
import { type AssetOutlook, assetsOutlook, basisText, NOTHING } from "@/lib/income-projection";

import { orderRows, type SortState } from "@/lib/table-sort";

import { EventualTag } from "./eventual-tag";
import { AccountValue } from "./projection-account";

const COLUMNS = ["confirmed", "announced", "projected", "expected", "low"] as const;
const HEADS = [
  ["quantity", "Cotas hoje"],
  ["confirmed", "Confirmado"],
  ["announced", "Anunciado"],
  ["projected", "Projetado"],
  ["expected", "Total normal"],
  ["low", "Total pessimista"],
  ["against", "Certo contra a projeção"],
] as const;
type Order = "ticker" | (typeof HEADS)[number][0];
const ROWS = 10;
const NUMBER = "py-2.5 pl-3 text-right align-top";

/** Quais ativos, quantas cotas e de onde sai cada valor: os 12 meses somados ou um mês só. */
export function OutlookAssets({
  current,
  months,
  currency,
  hidden,
}: {
  current: readonly IncomeOutlookMonth[];
  months: readonly IncomeOutlookMonth[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const [chosen, setChosen] = useState("");
  const [limit, setLimit] = useState(ROWS);
  const [sort, setSort] = useState<SortState<Order>>({ key: "expected", down: true });
  const every = [...current, ...months];
  const month = every.find((m) => m.month === chosen);
  const assets = orderRows(
    assetsOutlook(month ? [month] : months),
    (a) =>
      sort.key === "ticker"
        ? a.ticker
        : sort.key === "against"
          ? a.against && Number(a.against.difference)
          : Number(a[sort.key]),
    sort.down,
  );
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 className="font-semibold">Ativo por ativo</h3>
          <p className="text-muted text-sm">
            Passe o mouse ou toque num valor para ver a conta. O menor, embaixo dele, é quanto cada
            cota paga por vez.
          </p>
        </div>
        <label className={LABEL}>
          Mês
          <select
            className={FIELD}
            value={month?.month ?? ""}
            onChange={(e) => setChosen(e.target.value)}
          >
            <option value="">Os próximos 12 meses</option>
            {every.map((m) => (
              <option key={m.month} value={m.month}>
                {formatMonthLong(m.month)}
                {current.includes(m) ? " (o que falta)" : ""}
              </option>
            ))}
          </select>
        </label>
      </div>
      {assets.length === 0 ? (
        <p className="text-muted text-sm">Nada esperado neste mês.</p>
      ) : (
        <div
          tabIndex={0}
          role="region"
          aria-label="Projeção por ativo (role para os lados)"
          className="focus-visible:outline-brand overflow-x-auto rounded-lg focus-visible:outline-2"
        >
          <table className="w-full min-w-[60rem] text-sm tabular-nums">
            <thead className="text-muted text-xs">
              <tr>
                <SortHead
                  column="ticker"
                  label="Ativo"
                  text
                  className="text-left"
                  sort={sort}
                  onSort={setSort}
                />
                {HEADS.map(([column, label]) => (
                  <SortHead
                    key={column}
                    column={column}
                    label={label}
                    className="pl-3 text-right"
                    sort={sort}
                    onSort={setSort}
                  />
                ))}
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {assets.slice(0, limit).map((a) => (
                <tr key={a.ticker}>
                  <th scope="row" className="py-2.5 text-left align-top font-semibold">
                    {a.ticker}
                    {a.eventual !== NOTHING && (
                      <span className="mt-1 flex flex-wrap items-center gap-1.5 text-xs font-normal">
                        <EventualTag /> + {money(a.eventual)}
                      </span>
                    )}
                    <Why
                      asset={a}
                      oneMonth={month !== undefined}
                      currency={currency}
                      hidden={hidden}
                    />
                  </th>
                  <td className={NUMBER}>{formatQuantity(a.quantity, hidden)}</td>
                  {COLUMNS.map((column) => (
                    <td
                      key={column}
                      className={`${NUMBER} ${column === "expected" ? "font-semibold" : ""}`}
                    >
                      <AccountValue asset={a} column={column} currency={currency} hidden={hidden} />
                    </td>
                  ))}
                  <td className={NUMBER}>
                    {a.against === null ? (
                      <span className="text-muted">–</span>
                    ) : (
                      <>
                        {formatSignedMoney(a.against.difference, currency, hidden)}
                        <span className="text-muted block text-xs">
                          {money(a.against.certain)}; projetava {money(a.against.projected)}
                        </span>
                      </>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {assets.length > limit && (
        <ShowMore remaining={assets.length - limit} onClick={() => setLimit((n) => n + 20)} />
      )}
    </div>
  );
}

/** Num mês só, de onde saiu cada projeção. Nos 12 meses, em quais meses o ativo deve pagar. */
function Why({
  asset,
  oneMonth,
  currency,
  hidden,
}: {
  asset: AssetOutlook;
  /** A pessoa escolheu um mês; nos 12 meses, o de quem paga uma vez só vem escrito. */
  oneMonth: boolean;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const note = "text-muted block max-w-72 text-xs font-normal";
  if (asset.months.length > 1) {
    const paying = asset.months.filter((m) => m.asset.expected !== NOTHING);
    return (
      <span className={note}>
        {paying.length >= 12
          ? "todos os meses"
          : paying.map((m) => formatMonth(m.month)).join(", ")}
      </span>
    );
  }
  const [{ month, asset: item }] = asset.months;
  const paid = item.per_share;
  const when = !oneMonth && <span className={note}>{formatMonth(month)}</span>;
  if (paid === null) return when;
  const unit = (value: string) => formatPerUnit(value, currency, hidden);
  return (
    <>
      {when}
      {Number(paid.normal) > 0 && (
        <>
          <span className={note}>Normal: {basisText(month, item, "normal")}</span>
          <span className={note}>Pessimista: {basisText(month, item, "low")}</span>
        </>
      )}
      {paid.basis === "eventual" && (
        <span className={note}>
          {unit(paid.eventual)} por cota, {basisText(month, item, "normal")}
        </span>
      )}
    </>
  );
}

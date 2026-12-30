"use client";

import type { TaxMonth, TaxPool } from "@/lib/api";
import { compareDecimal } from "@/lib/analysis";
import { progressPercent } from "@/lib/decimal";
import { formatDate, formatMoney } from "@/lib/format";
import { monthTitle, yearMonths } from "@/lib/tax";

import { CheckTag } from "./cost-gap-notice";

export const POOL_LABEL: Record<TaxPool, string> = {
  comum: "Ações, ETF e BDR",
  fii: "FII",
  day_trade: "Day trade",
};
const POOLS: TaxPool[] = ["comum", "fii", "day_trade"];

const STATUS: Record<string, { text: string; tone: string }> = {
  paid: { text: "✓ Pago", tone: "text-gain" },
  paid_partial: { text: "! Pago a menor", tone: "text-warn-ink" },
  overdue: { text: "! Vencido", tone: "text-loss" },
  due: { text: "A pagar", tone: "text-ink" },
};

/**
 * O ano inteiro numa grade de 12 meses: a base e o imposto de cada tipo, a situação e o pagamento
 * do DARF e quanto as vendas de ações ocuparam do limite de isenção. Tocar leva ao detalhe do mês.
 */
export function YearGrid({
  months,
  year,
  today,
  hidden,
}: {
  months: TaxMonth[];
  year: number;
  today: string;
  hidden: boolean;
}) {
  return (
    <ul
      aria-label={`Os 12 meses de ${year}`}
      className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4"
    >
      {yearMonths(months, year).map(({ month, item }) =>
        item ? (
          <MonthTile key={month} item={item} hidden={hidden} />
        ) : (
          <li
            key={month}
            className="border-line text-muted flex items-baseline justify-between gap-3 self-start rounded-xl border border-dashed p-4 text-sm"
          >
            <span>{monthTitle(month).split(" ")[0]}</span>
            <span className="text-xs">{month > today.slice(0, 7) ? "Ainda não" : "Sem venda"}</span>
          </li>
        ),
      )}
    </ul>
  );
}

function MonthTile({ item, hidden }: { item: TaxMonth; hidden: boolean }) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const positive = (value: string) => compareDecimal(value, "0") > 0;
  // Oculta: a situação diria se o mês tem imposto.
  const status = item.status && !hidden ? STATUS[item.status] : undefined;
  const pools = POOLS.flatMap((key) => {
    const pool = item.pools.find((p) => p.pool === key);
    const used =
      pool &&
      [pool.result, pool.exempt_gain, pool.taxable].some((v) => compareDecimal(v, "0") !== 0);
    return pool && used ? [pool] : [];
  });
  const sold = positive(item.stock_sales);
  const over = compareDecimal(item.stock_sales, item.stock_exemption_limit) > 0;
  return (
    <li className="border-line flex flex-col gap-3 rounded-xl border p-4 text-sm">
      <div className="flex items-baseline justify-between gap-2">
        <h3 className="font-semibold">
          <a
            href={`#apuracao-${item.month}`}
            className="focus-visible:outline-brand rounded-sm underline-offset-4 hover:underline focus-visible:outline-2"
          >
            {monthTitle(item.month).split(" ")[0]}
            <span className="sr-only"> de {item.month.slice(0, 4)}: ver o detalhe</span>
          </a>
          {item.uncertain && <CheckTag />}
        </h3>
        {!hidden && (
          <span className={`text-xs font-semibold ${status?.tone ?? "text-muted"}`}>
            {status?.text ?? (positive(item.carried_out) ? "Soma no próximo" : "Nada a pagar")}
          </span>
        )}
      </div>
      {pools.length > 0 && (
        <table className="w-full text-xs tabular-nums">
          <thead className="text-muted">
            <tr>
              <th scope="col" className="pb-1 text-left font-medium">
                Tipo
              </th>
              <th scope="col" className="pb-1 text-right font-medium">
                Base
              </th>
              <th scope="col" className="pb-1 text-right font-medium">
                Imposto
              </th>
            </tr>
          </thead>
          <tbody>
            {pools.map((pool) => (
              <tr key={pool.pool} className="border-line border-t">
                <th scope="row" className="py-1.5 pr-2 text-left font-normal">
                  {POOL_LABEL[pool.pool]}
                  {positive(pool.exempt_gain) && !hidden && (
                    <span className="text-gain block">lucro isento</span>
                  )}
                </th>
                <td className="py-1.5 pl-1 text-right align-top">{money(pool.taxable)}</td>
                <td className="py-1.5 pl-1 text-right align-top">{money(pool.tax)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {sold && (
        <div className="flex flex-col gap-1 text-xs">
          <span className="text-muted flex flex-wrap justify-between gap-x-2 tabular-nums">
            <span>Vendas de ações {money(item.stock_sales)}</span>
            <span>limite {money(item.stock_exemption_limit)}</span>
          </span>
          {!hidden && (
            <span aria-hidden="true" className="bg-mist h-1.5 overflow-hidden rounded-full">
              <span
                className={`block h-full rounded-full ${over ? "bg-loss" : "bg-brand"}`}
                style={{
                  width: `${progressPercent(item.stock_sales, item.stock_exemption_limit)}%`,
                }}
              />
            </span>
          )}
          {over && !hidden && <span className="text-loss">Passou do limite de isenção</span>}
        </div>
      )}
      <dl className="border-line mt-auto flex justify-between gap-2 border-t pt-2">
        <div>
          <dt className="text-muted text-xs">DARF</dt>
          <dd className="font-semibold tabular-nums">{money(item.darf)}</dd>
        </div>
        {!hidden && (item.payment || (positive(item.darf) && item.due_date)) && (
          <div className="text-right">
            <dt className="text-muted text-xs">
              {item.payment ? "Pago em" : item.status === "overdue" ? "Venceu em" : "Vence em"}
            </dt>
            <dd className="tabular-nums">{formatDate(item.payment?.paid_on ?? item.due_date!)}</dd>
          </div>
        )}
      </dl>
    </li>
  );
}

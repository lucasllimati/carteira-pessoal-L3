"use client";

import { useState } from "react";

import { Segmented } from "@/components/segmented";
import { ShowMore } from "@/components/show-more";
import { KPI_3, KPI_LABEL } from "@/components/ui";
import { type CurrencyCode, formatDate, formatMoney } from "@/lib/format";
import { type HistoryPayment, lastPayments, type PaidOnce } from "@/lib/income-history";
import { count } from "@/lib/plural";

import { Change } from "./history-card";

const COUNTS = [
  { value: "3", label: "3" },
  { value: "6", label: "6" },
  { value: "12", label: "12" },
  { value: "24", label: "24" },
] as const;
const ROWS = 8;

/** Último, média, menor e maior dos últimos pagamentos: do conjunto filtrado e por ativo. */
export function LastPaymentsPanel({
  payments,
  currency,
  hidden,
  today,
}: {
  payments: readonly HistoryPayment[];
  currency: CurrencyCode;
  hidden: boolean;
  today: string;
}) {
  const [size, setSize] = useState<(typeof COUNTS)[number]["value"]>("12");
  const [limit, setLimit] = useState(ROWS);
  const { all, tickers } = lastPayments(payments, Number(size), today);
  if (all === null) return null;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const single = tickers.length === 1;
  const when = (p: PaidOnce) => (single ? formatDate(p.day) : `${p.ticker}, ${formatDate(p.day)}`);
  return (
    <section
      aria-labelledby="ultimos-proventos"
      className="border-line flex flex-col gap-4 border-t pt-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 id="ultimos-proventos" className="font-semibold">
            Últimos {count(all.count, "pagamento")}
          </h3>
          <p className="text-muted max-w-prose text-sm">
            Valor total que caiu, e não por cota: comprar mais também aumenta. O que o mesmo ativo
            pagou no mesmo dia conta como um pagamento.
          </p>
        </div>
        <Segmented
          label="Quantos pagamentos contar"
          options={COUNTS}
          value={size}
          onChange={setSize}
        />
      </div>
      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Fact label="Último" value={money(all.last.amount)} note={when(all.last)} />
        <Fact label="Média" value={money(all.average)} note="por pagamento" />
        <Fact label="Menor" value={money(all.min.amount)} note={when(all.min)} />
        <Fact label="Maior" value={money(all.max.amount)} note={when(all.max)} />
      </dl>
      {!single && (
        <div
          tabIndex={0}
          role="region"
          aria-label="Últimos pagamentos de cada ativo (role para os lados)"
          className="focus-visible:outline-brand overflow-x-auto rounded-lg focus-visible:outline-2"
        >
          <table className="w-full min-w-[36rem] text-sm tabular-nums">
            <thead className="text-muted text-xs">
              <tr>
                <th scope="col" className="py-2 text-left font-medium">
                  Ativo
                </th>
                {["Último", "Média", "Menor", "Maior", "Último contra a média"].map((name) => (
                  <th key={name} scope="col" className="py-2 pl-3 text-right font-medium">
                    {name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {tickers.slice(0, limit).map((t) => (
                <tr key={t.ticker}>
                  <th scope="row" className="py-2.5 text-left font-semibold">
                    {t.ticker}
                    <span className="text-muted block text-xs font-normal">
                      {count(t.count, "pagamento")}
                    </span>
                  </th>
                  <td className="py-2.5 pl-3 text-right">
                    {money(t.last.amount)}
                    <span className="text-muted block text-xs">{formatDate(t.last.day)}</span>
                  </td>
                  <td className="py-2.5 pl-3 text-right">{money(t.average)}</td>
                  <td className="py-2.5 pl-3 text-right">{money(t.min.amount)}</td>
                  <td className="py-2.5 pl-3 text-right">{money(t.max.amount)}</td>
                  <td className="py-2.5 pl-3 text-right">
                    <Change value={t.count > 1 ? t.lastVsAverage : null} hidden={hidden} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!single && tickers.length > limit && (
        <ShowMore remaining={tickers.length - limit} onClick={() => setLimit((n) => n + 20)} />
      )}
    </section>
  );
}

function Fact({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="bg-mist flex flex-col gap-0.5 rounded-xl p-3">
      <dt className={KPI_LABEL}>{label}</dt>
      <dd className={KPI_3}>{value}</dd>
      <dd className="text-muted text-xs">{note}</dd>
    </div>
  );
}

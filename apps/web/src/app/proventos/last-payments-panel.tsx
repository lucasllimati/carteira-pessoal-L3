"use client";

import { useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { Segmented } from "@/components/segmented";
import { ShowMore } from "@/components/show-more";
import { Sparkline } from "@/components/sparkline";
import { BTN_LINK, KPI_3, KPI_LABEL } from "@/components/ui";
import {
  type CurrencyCode,
  formatDate,
  formatMoney,
  formatPerUnit,
  toChartNumber,
} from "@/lib/format";
import {
  type HistoryPayment,
  type LastPayments,
  lastPayments,
  type PaidOnce,
  type PaymentMeasure,
} from "@/lib/income-history";
import { count } from "@/lib/plural";

import { Change } from "./history-card";

const COUNTS = [
  { value: "3", label: "3" },
  { value: "6", label: "6" },
  { value: "12", label: "12" },
  { value: "24", label: "24" },
] as const;
const ROWS = 8;
const MEASURES: { value: PaymentMeasure; label: string }[] = [
  { value: "unit", label: "Por cota" },
  { value: "total", label: "Valor que caiu" },
];

/**
 * Último, média, menor e maior dos últimos pagamentos, por ativo. "Por cota" diz se o ativo paga
 * mais ou menos do que antes; o valor que caiu também muda quando a pessoa compra ou vende.
 */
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
  const [measure, setMeasure] = useState<PaymentMeasure>("unit");
  const [open, setOpen] = useState<string | null>(null);
  const { all, tickers, unknown } = lastPayments(payments, Number(size), today, measure);
  if (all === null && unknown === 0) return null;
  const perUnit = measure === "unit";
  const money = (value: string) =>
    perUnit ? formatPerUnit(value, currency, hidden) : formatMoney(value, currency, hidden);
  const single = tickers.length === 1;
  const shown = single ? tickers[0] : tickers.find((t) => t.ticker === open);
  const when = (p: PaidOnce) => (single ? formatDate(p.day) : `${p.ticker}, ${formatDate(p.day)}`);
  return (
    <section
      aria-labelledby="ultimos-proventos"
      className="border-line flex flex-col gap-4 border-t pt-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h3 id="ultimos-proventos" className="font-semibold">
            Últimos {count(Number(size), "pagamento")} de cada ativo
          </h3>
          <p className="text-muted text-sm">
            {perUnit
              ? "Quanto cada cota pagou, já sem imposto e em cotas de hoje: comprar mais não muda o número. Toque num ativo para ver a evolução."
              : "O valor que caiu na conta: comprar mais também aumenta."}{" "}
            O que o mesmo ativo pagou no mesmo dia conta como um pagamento.
          </p>
        </div>
        <div className="flex flex-wrap gap-3">
          <Segmented
            label="Valor por cota ou total"
            options={MEASURES}
            value={measure}
            onChange={setMeasure}
          />
          <Segmented
            label="Quantos pagamentos contar"
            options={COUNTS}
            value={size}
            onChange={setSize}
          />
        </div>
      </div>
      {/* Juntar ativos diferentes por cota não diz nada: aí só a tabela. */}
      {all !== null && (single || !perUnit) && (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <Fact label="Último" value={money(all.last.amount)} note={when(all.last)} />
          <Fact label="Média" value={money(all.average)} note="por pagamento" />
          <Fact label="Menor" value={money(all.min.amount)} note={when(all.min)} />
          <Fact label="Maior" value={money(all.max.amount)} note={when(all.max)} />
        </dl>
      )}
      {perUnit && unknown > 0 && (
        <p className="text-muted text-xs">
          {count(unknown, "pagamento ficou", "pagamentos ficaram")} de fora: não se sabe quantas
          cotas havia, ou são de um recibo de subscrição.
        </p>
      )}
      {tickers.length > 1 && (
        <div
          tabIndex={0}
          role="region"
          aria-label="Últimos pagamentos de cada ativo (role para os lados)"
          className="focus-visible:outline-brand overflow-x-auto rounded-lg focus-visible:outline-2"
        >
          <table className="w-full min-w-[42rem] text-sm tabular-nums">
            <thead className="text-muted text-xs">
              <tr>
                <th scope="col" className="py-2 text-left font-medium">
                  Ativo
                </th>
                {["Último", "Média", "Menor", "Maior", "Evolução", "Último contra a média"].map(
                  (name) => (
                    <th key={name} scope="col" className="py-2 pl-3 text-right font-medium">
                      {name}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {tickers.slice(0, limit).map((t) => (
                <tr key={t.ticker}>
                  <th scope="row" className="py-2.5 text-left font-semibold">
                    <button
                      type="button"
                      className={BTN_LINK}
                      aria-expanded={open === t.ticker}
                      aria-label={`Evolução de ${t.ticker}`}
                      onClick={() => setOpen(open === t.ticker ? null : t.ticker)}
                    >
                      {t.ticker}
                    </button>
                    <span className="text-muted block text-xs font-normal">
                      {count(t.count, "pagamento")}
                    </span>
                  </th>
                  <td className="py-2.5 pl-3 text-right">
                    {money(t.last.amount)}
                    <span className="text-muted block text-xs">{formatDate(t.last.day)}</span>
                  </td>
                  <td className="py-2.5 pl-3 text-right">{money(t.average)}</td>
                  <td className="py-2.5 pl-3 text-right">
                    {money(t.min.amount)}
                    <span className="text-muted block text-xs">{formatDate(t.min.day)}</span>
                  </td>
                  <td className="py-2.5 pl-3 text-right">
                    {money(t.max.amount)}
                    <span className="text-muted block text-xs">{formatDate(t.max.day)}</span>
                  </td>
                  <td className="py-2.5 pl-3">
                    {!hidden && (
                      <span className="flex justify-end">
                        <Sparkline
                          points={t.paid.map((p) => ({ close: p.amount }))}
                          change={null}
                          label={`${t.ticker}, do mais antigo ao mais novo`}
                        />
                      </span>
                    )}
                  </td>
                  <td className="py-2.5 pl-3 text-right">
                    <Change value={t.count > 1 ? t.lastVsAverage : null} hidden={hidden} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {tickers.length > limit && (
        <ShowMore remaining={tickers.length - limit} onClick={() => setLimit((n) => n + 20)} />
      )}
      {shown && (
        <PaymentEvolution
          paid={shown}
          name={perUnit ? "Por cota" : "Valor que caiu"}
          money={money}
          hidden={hidden}
        />
      )}
    </section>
  );
}

/** Cada pagamento do ativo numa coluna, do mais antigo ao mais novo. */
function PaymentEvolution({
  paid,
  name,
  money,
  hidden,
}: {
  paid: LastPayments;
  name: string;
  money: (value: string) => string;
  hidden: boolean;
}) {
  return (
    <div role="status" className="flex flex-col gap-2">
      <h4 className="text-sm font-semibold">
        {paid.ticker}: média {money(paid.average)}, de {money(paid.min.amount)} a{" "}
        {money(paid.max.amount)}
      </h4>
      <ColumnChart
        hidden={hidden}
        heightClass="h-40"
        columnName="Pagamento"
        ariaLabel={`Pagamentos de ${paid.ticker}`}
        series={[{ name, colorClass: "bg-series-1" }]}
        compare
        formatTick={(value) => money(String(value))}
        columns={paid.paid.map((p) => ({
          key: p.day,
          label: formatDate(p.day).slice(3),
          title: formatDate(p.day),
          values: [toChartNumber(p.amount)],
          texts: [money(p.amount)],
        }))}
      />
    </div>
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

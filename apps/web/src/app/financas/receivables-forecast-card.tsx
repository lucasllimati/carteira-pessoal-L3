"use client";

import { IndexChart } from "@/components/charts/index-chart";
import { CARD, CARD_TITLE, KPI_1, KPI_3, KPI_LABEL, NOTICE, SUBTITLE } from "@/components/ui";
import type { CashAhead, Receivable } from "@/lib/api";
import {
  formatCompactMoney,
  formatDate,
  formatDay,
  formatMoney,
  toChartNumber,
} from "@/lib/format";
import { count } from "@/lib/plural";
import { receivablesForecast, shortDay, shortWithout } from "@/lib/receivables-forecast";

/** "Se todos pagarem no dia de cobrar": o saldo esperado, com e sem esse dinheiro. */
export function ReceivablesForecastCard({
  items,
  ahead,
  today,
  hidden,
}: {
  items: readonly Receivable[];
  ahead: CashAhead;
  today: string;
  hidden: boolean;
}) {
  const forecast = receivablesForecast(items, ahead, today);
  if (forecast === null) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const { days, last, overdue, left } = forecast;
  const short = shortDay(forecast);
  const alone = shortWithout(forecast);
  const notes = [
    overdue > 0 &&
      `${count(overdue, "cobrança que já passou do dia conta", "cobranças que já passaram do dia contam")} como ${overdue === 1 ? "paga" : "pagas"} hoje.`,
    left > 0 &&
      `${count(left, "valor ficou", "valores ficaram")} de fora: sem dia de cobrar, em dólar ou daqui a mais de 6 meses.`,
  ].filter(Boolean);
  return (
    <section aria-labelledby="saldo-esperado" className={CARD}>
      <div>
        <h2 id="saldo-esperado" className={CARD_TITLE}>
          Se todos pagarem no dia de cobrar
        </h2>
        <p className={`${KPI_1} mt-1`}>{money(last.expected)}</p>
        <p className={SUBTITLE}>
          É o saldo esperado em {formatDate(last.day)}, depois do último pagamento. Conta corrente e
          dinheiro, já com as contas marcadas até lá. Não desconta o gasto do dia a dia nem o que
          você deve a outras pessoas.
        </p>
      </div>
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
        <div>
          <dt className={KPI_LABEL}>Saldo hoje</dt>
          <dd className={KPI_3}>{money(ahead.start)}</dd>
        </div>
        <div>
          <dt className={KPI_LABEL}>Vai entrar</dt>
          <dd className={`${KPI_3} text-gain`}>{money(forecast.total)}</dd>
        </div>
        <div>
          <dt className={KPI_LABEL}>Se ninguém pagar</dt>
          <dd className={KPI_3}>{money(last.without)}</dd>
          <dd className="text-muted text-xs">em {formatDate(last.day)}</dd>
        </div>
      </dl>
      {(short || alone) && (
        <p className={`${NOTICE} text-sm`}>
          {short
            ? `Mesmo com todos pagando em dia, pode faltar dinheiro em ${formatDate(short.day)}.`
            : `Se ninguém pagar, pode faltar dinheiro em ${formatDate(alone?.day ?? "")}. Com todos pagando em dia, dá.`}
        </p>
      )}
      {!hidden && (
        <IndexChart
          dates={days.map((d) => d.day)}
          labels={days.map((d) => `${d.day.slice(8)}/${d.day.slice(5, 7)}`)}
          titles={days.map((d) => formatDay(d.day))}
          series={[
            {
              key: "com",
              name: "Se todos pagarem",
              color: "var(--series-1)",
              main: true,
              values: days.map((d) => toChartNumber(d.expected)),
              texts: days.map((d) => money(d.expected)),
            },
            {
              key: "sem",
              name: "Se ninguém pagar",
              color: "var(--series-2)",
              values: days.map((d) => toChartNumber(d.without)),
              texts: days.map((d) => money(d.without)),
            },
          ]}
          ariaLabel="Saldo esperado com e sem o que te devem"
          heightClass="h-40"
          baseline={0}
          formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
        />
      )}
      <ul className="divide-line divide-y text-sm" aria-label="Pagamentos esperados">
        {days
          .filter((d) => d.payments.length > 0)
          .map((d) => (
            <li key={d.day} className="flex flex-col gap-1 py-3 first:pt-0 last:pb-0">
              <p className="flex items-baseline justify-between gap-4">
                <span className="font-semibold">
                  {d.day === today ? "Hoje" : formatDate(d.day)}
                </span>
                <span className="text-right tabular-nums">
                  <span className="text-muted">saldo </span>
                  <span className="font-semibold">{money(d.expected)}</span>
                </span>
              </p>
              {d.payments.map((p) => (
                <p key={p.key} className="flex items-baseline justify-between gap-4">
                  <span className="min-w-0 break-words">
                    {p.who}
                    {p.reason && <span className="text-muted"> · {p.reason}</span>}
                  </span>
                  <span className="text-gain shrink-0 tabular-nums">{money(p.amount)}</span>
                </p>
              ))}
            </li>
          ))}
      </ul>
      {notes.length > 0 && <p className="text-muted text-sm">{notes.join(" ")}</p>}
    </section>
  );
}

"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import type * as api from "@/lib/api";
import { amountStats } from "@/lib/chart-stats";
import { divideMoney, sumMoney } from "@/lib/decimal";
import {
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
  type CurrencyCode,
} from "@/lib/format";

import { AnnouncedList } from "./announced-list";

const MAX_AGENDA = 8;

/**
 * O que vem pela frente: a agenda (pagamentos já registrados com data futura) e a
 * referência dos próximos 12 meses "se repetir" o último ano nos ativos que continuam na
 * carteira. Oculto: sem valores e sem gráfico.
 */
export function OutlookCard({
  outlook,
  events,
  announced,
  currency,
  today,
  hidden,
}: {
  outlook: api.IncomeOutlookMonth[];
  events: api.IncomeEventItem[];
  announced: api.IncomeAnnounced[];
  currency: CurrencyCode;
  today: string;
  hidden: boolean;
}) {
  const months = outlook.filter((m) => m.currency === currency);
  const upcoming = events
    .filter((e) => e.currency === currency && e.pay_date > today)
    .sort((a, b) => a.pay_date.localeCompare(b.pay_date));
  const waiting = currency === "BRL" ? announced : []; // a B3 anuncia em reais
  if (months.every((m) => m.expected === "0.00") && upcoming.length + waiting.length === 0) {
    return null;
  }
  // Sem nada no último ano nem anunciado como provento, não há total nem gráfico a mostrar.
  const reference = months.some((m) => m.expected !== "0.00");
  const total = sumMoney(months.map((m) => m.expected));
  const stats = amountStats(months.map((m) => ({ key: m.month, amount: m.expected })));
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <section
      aria-labelledby="proventos-pela-frente"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5"
    >
      <div>
        <h2 id="proventos-pela-frente" className="font-display text-lg font-semibold">
          O que vem pela frente
        </h2>
        <p className={reference ? "text-muted text-sm" : "hidden"}>
          Próximos 12 meses se os ativos que você ainda tem repetirem o último ano, ou o já
          anunciado quando for maior. É uma referência, não uma promessa.
        </p>
      </div>
      {reference && (
        <>
          <p className="font-display text-2xl font-semibold tabular-nums">
            {formatMoney(total, currency, hidden)}
            <span className="text-muted text-sm font-normal"> em 12 meses</span>
          </p>
          {hidden ? (
            <p className="text-muted text-sm">Gráfico escondido junto com os valores.</p>
          ) : (
            <>
              {stats && (
                <StatRow
                  stats={[
                    {
                      label: "Média por mês",
                      value: money(divideMoney(total, months.length)),
                      note: "esperado nos 12 meses",
                    },
                    {
                      label: "Melhor mês",
                      value: money(stats.best.amount),
                      note: formatMonthLong(stats.best.key),
                    },
                    {
                      label: "Já anunciado",
                      value: money(sumMoney(months.map((m) => m.announced))),
                      note: "com valor e data informados",
                    },
                    {
                      label: "Meses sem previsão",
                      value: String(months.filter((m) => m.expected === "0.00").length),
                      note: `de ${months.length}`,
                    },
                  ]}
                />
              )}
              <ColumnChart
                heightClass="h-40"
                ariaLabel="Proventos esperados nos próximos 12 meses"
                series={[{ name: "Esperado", colorClass: "bg-series-1" }]}
                formatTick={(value) => formatCompactMoney(value, currency, hidden)}
                columns={months.map((m) => ({
                  key: m.month,
                  label: formatMonth(m.month),
                  title: formatMonthLong(m.month),
                  values: [toChartNumber(m.expected)],
                  texts: [
                    m.announced === "0.00"
                      ? formatMoney(m.expected, currency, hidden)
                      : `${formatMoney(m.expected, currency, hidden)} (anunciado ${formatMoney(m.announced, currency, hidden)})`,
                  ],
                }))}
              />
            </>
          )}
        </>
      )}
      <div className="flex flex-col gap-2">
        <h3 className="font-semibold">Agenda</h3>
        {upcoming.length === 0 ? (
          <p className="text-muted text-sm">
            Nenhum pagamento futuro registrado. A busca na B3 registra os anúncios cuja data com já
            passou.
          </p>
        ) : (
          <ul className="divide-line divide-y text-sm">
            {upcoming.slice(0, MAX_AGENDA).map((e) => (
              <li key={e.id} className="flex flex-wrap justify-between gap-x-3 py-1.5">
                <span>
                  <span className="tabular-nums">{formatDate(e.pay_date)}</span> ·{" "}
                  <span className="font-medium">{e.ticker}</span>
                </span>
                <span className="tabular-nums">{formatMoney(e.amount, currency, hidden)}</span>
              </li>
            ))}
          </ul>
        )}
        {upcoming.length > MAX_AGENDA && (
          <p className="text-muted text-xs">E mais {upcoming.length - MAX_AGENDA} no extrato.</p>
        )}
      </div>
      <AnnouncedList items={waiting} hidden={hidden} />
    </section>
  );
}

"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import { StatRow } from "@/components/charts/stat-row";
import type * as api from "@/lib/api";
import { amountStats, outlookParts } from "@/lib/chart-stats";
import { divideMoney, subtractMoney, sumMoney } from "@/lib/decimal";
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
import { CARD } from "@/components/ui";

const MAX_AGENDA = 8;

const PART_NAMES = [
  ["recorded", "lançado"],
  ["estimated", "estimado"],
  ["announced", "anunciado"],
] as const;

function columnText(m: api.IncomeOutlookMonth, money: (value: string) => string): string {
  const parts = PART_NAMES.filter(([key]) => m[key] !== "0.00").map(
    ([key, name]) => `${name} ${money(m[key])}`,
  );
  return parts.length === 0 ? money(m.expected) : `${money(m.expected)} (${parts.join(", ")})`;
}

/**
 * O que vem pela frente: a agenda (pagamentos já registrados com data futura) e a faixa dos
 * próximos 12 meses: do que já está confirmado até "se repetir" o último ano, pelas cotas de
 * hoje, nos ativos que continuam na carteira. A ponta de cima se abre em lançado (real), estimado (data com que passou),
 * anunciado (data com por vir, pela quantidade de hoje) e o que vem só da repetição.
 * Oculto: sem valores e sem gráfico.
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
  const parts = outlookParts(months);
  const confirmed = sumMoney([parts.recorded, parts.estimated, parts.announced]);
  const repeated = subtractMoney(total, confirmed);
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <section aria-labelledby="proventos-pela-frente" className={CARD}>
      <div>
        <h2 id="proventos-pela-frente" className="font-display text-lg font-semibold">
          O que vem pela frente
        </h2>
        <p className={reference ? "text-muted text-sm" : "hidden"}>
          Próximos 12 meses. O menor valor é o que já está lançado, estimado ou anunciado na B3. O
          maior soma o que os seus ativos pagaram por cota no último ano, vezes as cotas de hoje. É
          uma referência, não uma promessa.
        </p>
      </div>
      {reference && (
        <>
          <p className="font-display text-2xl font-semibold tabular-nums">
            {confirmed === total
              ? money(total)
              : confirmed === "0.00"
                ? `até ${money(total)}`
                : `${money(confirmed)} a ${money(total)}`}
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
                      note: "se o último ano se repetir",
                    },
                    {
                      label: "Melhor mês",
                      value: money(stats.best.amount),
                      note: formatMonthLong(stats.best.key),
                    },
                    {
                      label: "Meses sem previsão",
                      value: String(months.filter((m) => m.expected === "0.00").length),
                      note: `de ${months.length}`,
                    },
                  ]}
                />
              )}
              <div className="flex flex-col gap-2">
                <h3 className="text-sm font-semibold">De onde vem o maior valor</h3>
                <StatRow
                  stats={[
                    {
                      label: "Lançado",
                      value: money(parts.recorded),
                      note: "do arquivo da B3 ou à mão",
                    },
                    {
                      label: "Estimado",
                      value: money(parts.estimated),
                      note: "pela posição na data com",
                    },
                    {
                      label: "Anunciado",
                      value: money(parts.announced),
                      note: "data com por vir, pela quantidade de hoje",
                    },
                    {
                      label: "Repetição do último ano",
                      value: money(repeated),
                      note: "por cota, com as cotas de hoje",
                    },
                  ]}
                />
              </div>
              <ColumnChart
                hidden={hidden}
                heightClass="h-40"
                footer={{ total: [0], mean: [0] }}
                ariaLabel="Proventos esperados nos próximos 12 meses"
                series={[{ name: "Esperado", colorClass: "bg-series-1" }]}
                formatTick={(value) => formatCompactMoney(value, currency, hidden)}
                columns={months.map((m) => ({
                  key: m.month,
                  label: formatMonth(m.month),
                  title: formatMonthLong(m.month),
                  values: [toChartNumber(m.expected)],
                  texts: [columnText(m, money)],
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

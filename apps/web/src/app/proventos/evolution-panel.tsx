"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import { KPI_3, KPI_LABEL } from "@/components/ui";
import {
  type CurrencyCode,
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatPercent,
  toChartNumber,
} from "@/lib/format";
import type { Evolution } from "@/lib/income-history";

import { Change } from "./history-card";

/** O recebido por mês contra o mês anterior e contra o mesmo mês do ano passado. */
export function EvolutionPanel({
  evolution,
  currency,
  hidden,
}: {
  evolution: Evolution;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const { months, latest, twelve } = evolution;
  if (months.length === 0) return null;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const text = (value: string | null) => (value === null ? "—" : formatPercent(value, hidden));
  return (
    <section
      aria-labelledby="evolucao-proventos"
      className="border-line flex flex-col gap-4 border-t pt-4"
    >
      <div>
        <h3 id="evolucao-proventos" className="font-semibold">
          Evolução contra o ano passado
        </h3>
        <p className="text-muted text-sm">
          A coluna é o recebido no mês; o traço é o mesmo mês do ano anterior. O mês em curso ainda
          pode receber, por isso fica sem comparação.
        </p>
      </div>
      <dl className="grid gap-3 sm:grid-cols-3">
        {latest && (
          <>
            <Fact
              label={`${formatMonthLong(latest.month)} contra o mês anterior`}
              value={<Change value={latest.fromPrevious} hidden={hidden} />}
              note={`Recebido: ${money(latest.amount)}`}
            />
            <Fact
              label="Contra o mesmo mês do ano anterior"
              value={<Change value={latest.fromYearBefore} hidden={hidden} />}
              note={
                latest.yearBefore === null
                  ? "Ainda não havia proventos"
                  : `Era ${money(latest.yearBefore)}`
              }
            />
          </>
        )}
        <Fact
          label="12 meses contra os 12 anteriores"
          value={<Change value={twelve?.change ?? null} hidden={hidden} />}
          note={
            twelve
              ? `${money(twelve.now)} contra ${money(twelve.before)}`
              : "Precisa de dois anos de proventos"
          }
        />
      </dl>
      <ColumnChart
        hidden={hidden}
        footer={{ total: [0, 1], mean: [0] }}
        ariaLabel="Proventos recebidos por mês, comparados com o mesmo mês do ano anterior"
        series={[
          { name: "Recebido", colorClass: "bg-series-1" },
          { name: "Mesmo mês do ano anterior", colorClass: "bg-ink", kind: "mark" },
        ]}
        markers={months.map((m) => (m.yearBefore === null ? null : toChartNumber(m.yearBefore)))}
        extraNames={["Contra o mês anterior", "Contra o ano anterior"]}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        columns={months.map((m) => ({
          key: m.month,
          label: formatMonth(m.month),
          title: `${formatMonthLong(m.month)}${m.open ? " (em curso)" : ""}`,
          values: [toChartNumber(m.amount)],
          texts: [money(m.amount), m.yearBefore === null ? "—" : money(m.yearBefore)],
          extras: [text(m.fromPrevious), text(m.fromYearBefore)],
        }))}
      />
    </section>
  );
}

function Fact({ label, value, note }: { label: string; value: React.ReactNode; note: string }) {
  return (
    <div className="bg-mist flex flex-col gap-0.5 rounded-xl p-3">
      <dt className={KPI_LABEL}>{label}</dt>
      <dd className={KPI_3}>{value}</dd>
      <dd className="text-muted text-xs">{note}</dd>
    </div>
  );
}

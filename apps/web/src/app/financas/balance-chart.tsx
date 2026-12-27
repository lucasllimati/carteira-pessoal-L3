"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import { IndexChart } from "@/components/charts/index-chart";
import { type Stat, StatRow } from "@/components/charts/stat-row";
import { CARD, CARD_TITLE, KPI_1, SUBTITLE } from "@/components/ui";
import type { AccountClosing } from "@/lib/api";
import { lowestDay, monthMoves } from "@/lib/closing";
import {
  formatCompactMoney,
  formatDate,
  formatDay,
  formatMoney,
  isNegative,
  toChartNumber,
} from "@/lib/format";

const dayNumber = (day: string) => String(Number(day.slice(8)));

/** O saldo de uma conta dia a dia e, embaixo, o que entrou e saiu em cada dia. */
export function BalanceChart({ account, hidden }: { account: AccountClosing; hidden: boolean }) {
  const { currency, days } = account;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const tick = (value: number) => formatCompactMoney(value, currency, hidden);
  const { came, went } = monthMoves(account);
  const lowest = lowestDay(account);
  const moved = came !== "0.00" || went !== "0.00";
  const stats: Stat[] = [
    { label: "Começou com", value: money(account.starting) },
    { label: "Entrou", value: money(came) },
    { label: "Saiu", value: money(went) },
    ...(lowest && moved
      ? [
          {
            label: "Menor saldo",
            value: (
              <span className={!hidden && isNegative(lowest.balance) ? "text-loss" : ""}>
                {money(lowest.balance)}
              </span>
            ),
            note: `em ${formatDate(lowest.day)}`,
          },
        ]
      : []),
  ];
  return (
    <section aria-labelledby="saldo-conta" className={CARD}>
      <div>
        <h2 id="saldo-conta" className={CARD_TITLE}>
          Saldo de {account.name}
        </h2>
        <p className={`${KPI_1} mt-1`}>{money(account.balance)}</p>
        <p className={SUBTITLE}>No app, com transferências, caixinha e tudo o que mexe na conta.</p>
      </div>
      <StatRow stats={stats} />
      {!moved && <p className="text-muted text-sm">Nenhum movimento neste mês.</p>}
      {moved && !hidden && days.length > 1 && (
        <IndexChart
          dates={days.map((d) => d.day)}
          labels={days.map((d) => dayNumber(d.day))}
          titles={days.map((d) => formatDay(d.day))}
          series={[
            {
              key: "saldo",
              name: "Saldo no fim do dia",
              color: "var(--series-1)",
              main: true,
              values: days.map((d) => toChartNumber(d.balance)),
              texts: days.map((d) => money(d.balance)),
            },
          ]}
          ariaLabel={`Saldo de ${account.name} no fim de cada dia`}
          heightClass="h-48"
          baseline={0}
          formatTick={tick}
        />
      )}
      {moved && (
        <ColumnChart
          ariaLabel={`Quanto entrou e saiu de ${account.name} em cada dia`}
          columnName="Dia"
          diverging
          hidden={hidden}
          heightClass="h-40"
          series={[
            { name: "Entrou", colorClass: "bg-series-1" },
            { name: "Saiu", colorClass: "bg-series-2" },
          ]}
          extraNames={["Saldo no fim do dia"]}
          footer={{ total: [0, 1], mean: [] }}
          formatTick={tick}
          columns={days.map((d) => ({
            key: d.day,
            label: dayNumber(d.day),
            title: formatDay(d.day),
            values: [toChartNumber(d.came_in), toChartNumber(d.went_out)],
            texts: [money(d.came_in), money(d.went_out)],
            extras: [money(d.balance)],
          }))}
        />
      )}
    </section>
  );
}

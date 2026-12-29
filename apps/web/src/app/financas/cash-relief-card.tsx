"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { cashRelief } from "@/lib/cash-relief";
import { sumMoney } from "@/lib/decimal";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";

type LoanParts = { name: string; installments: api.Installment[] };

async function loadLoans(): Promise<LoanParts[]> {
  const open = (await api.listLoans()).filter((loan) => loan.next_payment !== null);
  return Promise.all(
    open.map(async ({ id, name }) => ({ name, installments: await api.listInstallments(id) })),
  );
}

/** Quando as parcelas acabam e o dinheiro volta a sobrar. Um extra: se falhar, some. */
export function CashReliefCard({
  months,
  hidden,
}: {
  months: api.ProjectionMonth[];
  hidden: boolean;
}) {
  const { state } = useResource(loadLoans);
  if (state.kind !== "ready") return null;
  return <CashRelief months={months} loans={state.data} hidden={hidden} />;
}

export function CashRelief({
  months,
  loans,
  hidden,
}: {
  months: Pick<api.ProjectionMonth, "month" | "installments">[];
  loans: LoanParts[];
  hidden: boolean;
}) {
  const found = cashRelief(months, loans);
  if (found.months.every((item) => item.total === "0.00")) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const interest = sumMoney(found.months.map((item) => item.interest));
  return (
    <section aria-labelledby="alivio" className={CARD}>
      <div>
        <h2 id="alivio" className={CARD_TITLE}>
          Quando as parcelas acabam
        </h2>
        <p className={SUBTITLE}>
          O que cartão e dívidas já tomam de cada mês. Só conta o que já foi comprado: parcela nova
          muda o desenho.
        </p>
      </div>
      <ColumnChart
        ariaLabel="Parcelas do cartão e das dívidas em cada mês"
        stacked
        hidden={hidden}
        heightClass="h-44"
        series={[
          { name: "Cartão", colorClass: "bg-series-1" },
          { name: "Dívidas, sem os juros", colorClass: "bg-[var(--cat-1)]" },
          { name: "Juros das dívidas", colorClass: "bg-series-2" },
        ]}
        extraNames={["Total"]}
        formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
        columns={found.months.map((item) => ({
          key: item.month,
          label: formatMonth(item.month),
          title: formatMonthLong(item.month),
          values: [item.card, item.principal, item.interest].map(toChartNumber),
          texts: [item.card, item.principal, item.interest].map(money),
          extras: [money(item.total)],
        }))}
      />
      {found.reliefs.length > 0 && (
        <div className="flex flex-col gap-1">
          <h3 className="font-semibold">O que fica livre</h3>
          <ul className="divide-line divide-y text-sm">
            {found.reliefs.map((item) => (
              <li
                key={`${item.month}-${item.name}`}
                className="flex flex-wrap justify-between gap-x-3 py-2"
              >
                <span className="min-w-0 break-words">
                  {item.name}
                  <span className="text-muted"> · a partir de {formatMonthLong(item.month)}</span>
                </span>
                <span className="font-semibold tabular-nums">{money(item.amount)} por mês</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {interest !== "0.00" && (
        <p className="text-muted text-sm">
          Só de juros das dívidas, são {money(interest)} nesses meses. Em Dívidas dá para ver quanto
          cai se você adiantar.
        </p>
      )}
    </section>
  );
}

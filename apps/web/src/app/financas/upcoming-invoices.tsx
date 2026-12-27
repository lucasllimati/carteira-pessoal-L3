"use client";

import { useCallback } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import {
  type CurrencyCode,
  formatCompactMoney,
  formatDate,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { whenFree } from "@/lib/when-free";

/** O que já está comprometido nas próximas faturas. Um extra: se falhar, some. */
export function UpcomingInvoices({
  cardId,
  month,
  currency,
  hidden,
}: {
  cardId: string;
  month: string;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const load = useCallback(
    () => whenFree(() => api.getUpcomingInvoices(cardId, month)),
    [cardId, month],
  );
  const { state } = useResource(load);
  if (state.kind !== "ready") return null;
  return <Upcoming items={state.data} currency={currency} hidden={hidden} />;
}

export function Upcoming({
  items,
  currency,
  hidden,
}: {
  items: api.UpcomingInvoice[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  // Só a deste mês não diz nada de novo: ela já está em cima.
  if (items.slice(1).every((item) => item.total === "0.00")) return null;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const next = items[1];
  return (
    <section aria-labelledby="proximas-faturas" className={CARD}>
      <div>
        <h2 id="proximas-faturas" className={CARD_TITLE}>
          Próximas faturas
        </h2>
        <p className={SUBTITLE}>
          {next && `A de ${formatDate(next.due)} já tem ${money(next.total)}. `}Só o que já foi
          comprado, com as parcelas que faltam. Compra nova soma.
        </p>
      </div>
      <ColumnChart
        ariaLabel="O que já está comprometido em cada fatura"
        stacked
        hidden={hidden}
        heightClass="h-40"
        series={[
          { name: "Já lançado", colorClass: "bg-series-1" },
          { name: "Parcelas a vir", colorClass: "bg-series-2" },
        ]}
        extraNames={["Total"]}
        footer={{ total: [0, 1, 2], mean: [] }}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        columns={items.map((item) => ({
          key: item.month,
          label: formatMonth(item.month),
          title: `Vence em ${formatMonthLong(item.month)}`,
          values: [
            Math.max(0, toChartNumber(item.purchases)),
            Math.max(0, toChartNumber(item.installments)),
          ],
          texts: [money(item.purchases), money(item.installments)],
          extras: [money(item.total)],
        }))}
      />
    </section>
  );
}

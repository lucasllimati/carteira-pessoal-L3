"use client";

import { ColumnChart } from "@/components/charts/column-chart";
import type { MagicAsset } from "@/lib/api";
import {
  formatMonth,
  formatMonthLong,
  formatPerUnit,
  formatQuantity,
  toChartNumber,
} from "@/lib/format";

/**
 * Desde janeiro: a quantidade do fim de cada mês contra o número mágico (com a média do
 * ano até ali e o preço de hoje) e o que cada cota pagou contra essa média. Dois
 * gráficos, um eixo cada.
 */
export function MonthDetail({ asset, hidden }: { asset: MagicAsset; hidden: boolean }) {
  const quantity = (value: string | null) => (value === null ? "—" : formatQuantity(value, hidden));
  const money = (value: string | null) =>
    value === null ? "—" : formatPerUnit(value, asset.currency, hidden);
  const magic = (value: number | null) => (value === null ? "—" : quantity(String(value)));
  const tick = (value: number) => formatQuantity(String(value), hidden);
  const moneyTick = (value: number) => formatPerUnit(String(value), asset.currency, hidden);

  if (asset.months.every((m) => m.average_per_unit === null)) {
    return (
      <p className="text-muted text-sm">
        {asset.ticker} ainda não pagou rendimento este ano. Quando pagar, o mês a mês aparece aqui.
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-2">
        <h3 className="font-semibold">Você tinha × número mágico</h3>
        <ColumnChart
          table={false}
          hidden={hidden}
          ariaLabel={`Quantidade e número mágico de ${asset.ticker} por mês`}
          formatTick={tick}
          maxLabels={12}
          series={[
            { name: "Você tinha", colorClass: "bg-series-1" },
            { name: "Número mágico", colorClass: "bg-ink", kind: "mark" },
          ]}
          markers={asset.months.map((m) => m.magic_number)}
          columns={asset.months.map((m) => ({
            key: m.month,
            label: formatMonth(m.month),
            title: formatMonthLong(m.month),
            values: [toChartNumber(m.quantity)],
            texts: [quantity(m.quantity), magic(m.magic_number)],
          }))}
        />
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="font-semibold">Rendimento por cota × média do ano</h3>
        <ColumnChart
          table={false}
          hidden={hidden}
          ariaLabel={`Rendimento por cota de ${asset.ticker} por mês`}
          formatTick={moneyTick}
          maxLabels={12}
          series={[
            { name: "Pago no mês", colorClass: "bg-series-2" },
            { name: "Média do ano até o mês", colorClass: "bg-ink", kind: "mark" },
          ]}
          markers={asset.months.map((m) =>
            m.average_per_unit === null ? null : toChartNumber(m.average_per_unit),
          )}
          columns={asset.months.map((m) => ({
            key: m.month,
            label: formatMonth(m.month),
            title: formatMonthLong(m.month),
            values: [toChartNumber(m.income_per_unit)],
            texts: [money(m.income_per_unit), money(m.average_per_unit)],
          }))}
        />
      </section>
      <div className="overflow-x-auto">
        <table className="w-full text-right text-sm tabular-nums">
          <caption className="text-muted mb-2 text-left text-xs">
            O número mágico de cada mês usa a média do ano até ele e o preço de hoje.
          </caption>
          <thead className="text-muted border-line border-b">
            <tr>
              {["Mês", "Pago por cota", "Média até o mês", "Número mágico", "Você tinha"].map(
                (title, index) => (
                  <th
                    key={title}
                    scope="col"
                    className={`px-2 py-2 font-medium ${index === 0 ? "text-left" : ""}`}
                  >
                    {title}
                  </th>
                ),
              )}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {asset.months.map((m) => (
              <tr key={m.month}>
                <th scope="row" className="px-2 py-2 text-left font-normal whitespace-nowrap">
                  {formatMonth(m.month)}
                </th>
                <td className="px-2 py-2">{money(m.income_per_unit)}</td>
                <td className="px-2 py-2">{money(m.average_per_unit)}</td>
                <td className="px-2 py-2 font-semibold">{magic(m.magic_number)}</td>
                <td className="px-2 py-2">{quantity(m.quantity)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

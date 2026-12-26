import { ColumnChart } from "@/components/charts/column-chart";
import type { CurrencyCode } from "@/lib/format";
import { formatCompactMoney, formatMoney, formatShare, toChartNumber } from "@/lib/format";
import { incomeSnowball, type SnowballYear } from "@/lib/income-snowball";
import type { YearRow } from "@/lib/year-by-year";

/** "Em 2024, os proventos cobriram 5,00% do dinheiro novo; em 2025, 25,01%." */
function story(years: SnowballYear[]): string | null {
  const known = years.filter((y) => y.coveredPct !== null);
  const last = known.at(-1);
  if (!last) return null;
  const say = (y: SnowballYear) => formatShare(y.coveredPct ?? "0");
  const when = (y: SnowballYear) => `${y.year}${y.partial ? " (até hoje)" : ""}`;
  if (known.length === 1)
    return `Em ${when(last)}, os proventos cobriram ${say(last)} do dinheiro novo.`;
  return `Em ${when(known[0])}, os proventos cobriram ${say(known[0])} do dinheiro novo; em ${when(last)}, ${say(last)}.`;
}

/**
 * "Bola de neve dos proventos": o dinheiro novo de cada ano dividido entre o que os
 * proventos cobriram e o que saiu do bolso (`lib/income-snowball.ts`). Some sem proventos.
 */
export function IncomeSnowball({
  rows,
  currency,
  hidden,
}: {
  rows: YearRow[];
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const years = incomeSnowball(rows);
  if (years.length === 0) return null;
  const money = (value: string) => formatMoney(value, currency, hidden);
  const summary = hidden ? null : story(years);
  return (
    <div className="flex min-w-0 flex-col gap-4">
      <div>
        <h3 className="font-display text-base font-semibold">Bola de neve dos proventos</h3>
        {summary && <p className="text-sm">{summary}</p>}
        <p className="text-muted text-sm">
          Dinheiro novo é compras menos vendas. O app não sabe de onde saiu cada real: a conta supõe
          que os proventos do ano foram reaplicados primeiro, e a sobra não passa para o ano
          seguinte.
        </p>
      </div>
      <ColumnChart
        ariaLabel={`Dinheiro novo por ano, entre proventos e bolso, em ${currency === "BRL" ? "reais" : "dólares"}`}
        columnName="Ano"
        footer={{ total: [0, 1, 2] }}
        stacked
        maxLabels={10}
        series={[
          { name: "Coberto pelos proventos", colorClass: "bg-series-1" },
          { name: "Do seu bolso", colorClass: "bg-series-2" },
          { name: "Proventos do ano", colorClass: "bg-ink", kind: "mark" },
        ]}
        markers={years.map((y) => toChartNumber(y.income))}
        columns={years.map((y) => ({
          key: String(y.year),
          label: String(y.year),
          title: y.partial ? `${y.year}, até hoje` : String(y.year),
          values: [toChartNumber(y.fromIncome), toChartNumber(y.fromPocket)],
          texts: [money(y.fromIncome), money(y.fromPocket), money(y.income)],
          extras: [
            y.coveredPct === null
              ? "vendeu mais do que comprou"
              : formatShare(y.coveredPct, hidden),
            money(y.accumulated),
          ],
        }))}
        extraNames={["Parte coberta", "Proventos acumulados"]}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        hidden={hidden}
      />
    </div>
  );
}

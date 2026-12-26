import type { Holding } from "@/lib/api";
import { formatCompactMoney, formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import {
  LADDER_INDEX_LABEL,
  LADDER_LABEL,
  type LadderIndex,
  maturityLadder,
  type MaturityYears,
  maturityYears,
} from "@/lib/maturity-ladder";
import { ColumnChart } from "@/components/charts/column-chart";
import { CARD } from "@/components/ui";

// A cor é do indexador, não da posição: sem CDI na carteira, a Selic continua laranja.
const INDEX_COLOR: Record<LadderIndex, string> = {
  cdi: "bg-[var(--cat-1)]",
  selic: "bg-[var(--cat-2)]",
  ipca: "bg-[var(--cat-3)]",
  prefixed: "bg-[var(--cat-4)]",
  other: "bg-[var(--cat-other)]",
};

/** Quanto volta em cada prazo. Some quando nada tem vencimento informado. */
export function MaturityCard({ holdings, hidden }: { holdings: Holding[]; hidden: boolean }) {
  const today = todayIso();
  const ladders = maturityLadder(holdings, today);
  const charts = maturityYears(holdings, today);
  if (ladders.length === 0) return null;
  return (
    <section aria-labelledby="vencimentos-titulo" className={CARD}>
      <div>
        <h2 id="vencimentos-titulo" className="font-display text-lg font-semibold">
          Quando o dinheiro volta
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Pelo vencimento que você informou e pelo último saldo, com reserva incluída. O app não
          projeta o rendimento até a data.
        </p>
      </div>
      {charts.map((chart) => (
        <YearsChart key={chart.currency} chart={chart} hidden={hidden} />
      ))}
      {ladders.map((ladder) => (
        <table key={ladder.currency} className="w-full text-sm">
          <caption className="text-muted pb-1 text-left">
            {ladder.currency === "BRL" ? "Em reais" : "Em dólares"}
          </caption>
          <thead className="sr-only">
            <tr>
              <th scope="col">Prazo</th>
              <th scope="col">Investimentos</th>
              <th scope="col">Saldo</th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {ladder.rows.map((row) => (
              <tr key={row.key}>
                <th scope="row" className="py-2 pr-3 text-left font-medium">
                  {LADDER_LABEL[row.key]}
                </th>
                <td className="text-muted py-2 pr-3 text-right tabular-nums">
                  {row.count} {row.count === 1 ? "item" : "itens"}
                </td>
                <td className="py-2 text-right font-semibold tabular-nums">
                  {formatMoney(row.total, ladder.currency, hidden)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ))}
    </section>
  );
}

/** Por ano de vencimento, empilhado por indexador. */
function YearsChart({ chart, hidden }: { chart: MaturityYears; hidden: boolean }) {
  const { currency, kinds, years } = chart;
  return (
    <div className="flex flex-col gap-3">
      <h3 className="font-semibold">
        {currency === "BRL" ? "Por ano e indexador" : "Por ano e indexador, em dólares"}
      </h3>
      <ColumnChart
        ariaLabel={`Saldo de hoje por ano de vencimento e indexador, em ${currency === "BRL" ? "reais" : "dólares"}`}
        columnName="Ano"
        stacked
        footer={{ total: [...kinds.map((_, i) => i), kinds.length] }}
        columns={years.map((y) => ({
          key: y.key,
          label: y.key,
          title: y.andLater ? `${y.year} ou depois` : String(y.year),
          values: kinds.map((kind) => Number(y.parts[kind])),
          texts: kinds.map((kind) => formatMoney(y.parts[kind], currency, hidden)),
          extras: [formatMoney(y.total, currency, hidden)],
        }))}
        series={kinds.map((kind) => ({
          name: LADDER_INDEX_LABEL[kind],
          colorClass: INDEX_COLOR[kind],
        }))}
        extraNames={["Total do ano"]}
        maxLabels={10}
        formatTick={(value) => formatCompactMoney(value, currency, hidden)}
        hidden={hidden}
      />
    </div>
  );
}

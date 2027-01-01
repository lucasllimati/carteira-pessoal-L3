import { StatRow } from "@/components/charts/stat-row";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { Prices } from "@/lib/api";
import { formatMonthLong, toChartNumber } from "@/lib/format";
import { GROUP_NAMES, ownText, pctText } from "@/lib/price-inflation";

const share = (value: string) => `${value.replace(".", ",")}%`;

/** O IPCA por grupo de gasto, com o peso do IBGE e o da pessoa lado a lado. */
export function PriceGroupsCard({ data, hidden }: { data: Prices | null; hidden: boolean }) {
  // O índice geral já está no topo: só vira linha se algum gasto da pessoa o usa.
  const rows = (data?.groups ?? [])
    .filter((row) => row.group !== "general" || row.own_share !== null)
    .sort((a, b) => toChartNumber(b.year_pct) - toChartNumber(a.year_pct));
  return (
    <section aria-labelledby="precos" className={CARD}>
      <div>
        <h2 id="precos" className={CARD_TITLE}>
          Quanto os preços subiram
        </h2>
        <p className={SUBTITLE}>
          {data
            ? `Nos 12 meses até ${formatMonthLong(data.month)}, o último que o IBGE publicou.`
            : "O IBGE não respondeu agora. Tente de novo mais tarde."}
        </p>
      </div>
      {data && (
        <>
          <StatRow
            stats={[
              {
                label: "No país (IPCA)",
                value: pctText(data.year_pct),
                note: `${pctText(data.month_pct)} só no último mês`,
              },
              {
                label: "No seu bolso",
                value: hidden ? "•••" : data.own_pct === null ? "—" : pctText(data.own_pct),
                note:
                  data.own_pct === null
                    ? "falta lançar gastos em Finanças"
                    : data.own_months < 12
                      ? `com os gastos de ${data.own_months} ${data.own_months === 1 ? "mês" : "meses"}`
                      : "com os seus gastos de 12 meses",
              },
            ]}
          />
          {!hidden && data.own_pct !== null && (
            <p className="font-medium">{ownText(data.own_pct, data.year_pct)}</p>
          )}
          <div
            role="region"
            tabIndex={0}
            aria-label="Preços por grupo"
            className="focus-visible:outline-brand relative overflow-x-auto rounded-md focus-visible:outline-2"
          >
            <table className="w-full min-w-[34rem] text-left text-sm tabular-nums">
              <caption className="sr-only">Variação e peso de cada grupo de gasto</caption>
              <thead className="text-muted text-xs">
                <tr>
                  <th scope="col" className="py-1.5 pr-3 font-medium">
                    Grupo
                  </th>
                  <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                    12 meses
                  </th>
                  <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                    Último mês
                  </th>
                  <th scope="col" className="py-1.5 pr-3 text-right font-medium">
                    Peso no IPCA
                  </th>
                  <th scope="col" className="py-1.5 text-right font-medium">
                    Peso no seu gasto
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.group} className="border-line border-t">
                    <th scope="row" className="py-2 pr-3 font-medium">
                      {GROUP_NAMES[row.group]}
                      {row.categories.length > 0 && (
                        <span className="text-muted block text-xs font-normal">
                          {row.categories.join(", ")}
                        </span>
                      )}
                    </th>
                    <td className="py-2 pr-3 text-right font-semibold">{pctText(row.year_pct)}</td>
                    <td className="py-2 pr-3 text-right">{pctText(row.month_pct)}</td>
                    <td className="py-2 pr-3 text-right">
                      {row.group === "general" ? "—" : share(row.weight)}
                    </td>
                    <td className="py-2 text-right">
                      {row.own_share === null ? "—" : hidden ? "•••" : share(row.own_share)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details className="text-muted text-sm">
            <summary className="cursor-pointer font-medium">
              Por que os dois números diferem
            </summary>
            <p className="mt-2">
              O IBGE acompanha os mesmos tipos de produto todo mês e dá a cada grupo o peso que ele
              tem no gasto de uma família média, de 1 a 40 salários mínimos. Se você gasta mais com
              comida do que essa família, a alta da comida pesa mais para você. Aqui a variação de
              cada grupo é a oficial, e o peso é o dos seus gastos em Finanças. O grupo vem do nome
              da categoria; sem um grupo claro, vale o IPCA geral. Nada dos seus gastos é enviado.
            </p>
          </details>
        </>
      )}
    </section>
  );
}

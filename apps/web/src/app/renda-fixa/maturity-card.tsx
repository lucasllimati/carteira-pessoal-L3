import type { Holding } from "@/lib/api";
import { formatMoney } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { LADDER_LABEL, maturityLadder } from "@/lib/maturity-ladder";

/** Quanto volta em cada prazo. Some quando nada tem vencimento informado. */
export function MaturityCard({ holdings, hidden }: { holdings: Holding[]; hidden: boolean }) {
  const ladders = maturityLadder(holdings, todayIso());
  if (ladders.length === 0) return null;
  return (
    <section
      aria-labelledby="vencimentos-titulo"
      className="bg-surface flex flex-col gap-4 rounded-2xl p-5 sm:p-6"
    >
      <div>
        <h2 id="vencimentos-titulo" className="font-display text-lg font-semibold">
          Quando o dinheiro volta
        </h2>
        <p className="text-muted max-w-prose text-sm">
          Pelo vencimento que você informou e pelo último saldo, com reserva incluída. O app não
          projeta o rendimento até a data.
        </p>
      </div>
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

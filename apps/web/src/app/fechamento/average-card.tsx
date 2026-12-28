"use client";

import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { formatMonthLong } from "@/lib/format";
import type { monthAverages } from "@/lib/month-average";
import { moreOrLess } from "@/lib/month-average";

/** O mês contra a média dos meses anteriores, para separar o atípico do costume. */
export function AverageCard({
  averages: { rows, months, yearAgo },
  money,
}: {
  averages: NonNullable<ReturnType<typeof monthAverages>>;
  money: (value: string) => string;
}) {
  return (
    <section aria-labelledby="fech-media" className={`${CARD} print:hidden`}>
      <div>
        <h2 id="fech-media" className={CARD_TITLE}>
          Foi um mês comum?
        </h2>
        <p className={SUBTITLE}>Contra a média dos {months} meses anteriores com movimento.</p>
      </div>
      <table className="w-full text-left text-sm">
        <thead className="text-muted">
          <tr>
            <th scope="col" className="py-1.5 font-medium">
              <span className="sr-only">O que</span>
            </th>
            <th scope="col" className="py-1.5 pl-3 text-right font-medium">
              Neste mês
            </th>
            <th scope="col" className="py-1.5 pl-3 text-right font-medium">
              Média
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y tabular-nums">
          {rows.map((row) => (
            <tr key={row.label}>
              <th scope="row" className="py-2 font-medium">
                {row.label}
                <span className="text-muted block font-normal">
                  {moreOrLess(row.diff, money) ?? "igual à média"}
                </span>
              </th>
              <td className="py-2 pl-3 text-right align-top">{money(row.now)}</td>
              <td className="text-muted py-2 pl-3 text-right align-top">{money(row.mean)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {yearAgo && (
        <p className="text-muted text-sm">
          Em {formatMonthLong(yearAgo.month)}: entrou {money(yearAgo.values[0])}, saiu{" "}
          {money(yearAgo.values[1])} e{" "}
          {yearAgo.values[2].startsWith("-")
            ? `faltou ${money(yearAgo.values[2].slice(1))}`
            : `sobrou ${money(yearAgo.values[2])}`}
          .{yearAgo.values[3] !== "0.00" && ` Os proventos foram ${money(yearAgo.values[3])}.`}
        </p>
      )}
    </section>
  );
}

"use client";

import { Card, CardHeader, Pulse } from "@/components/card";
import { SignedMoney } from "@/components/finance";
import { LoadError } from "@/components/load-error";
import type { Resource } from "@/components/use-resource";
import type { ValueHistory } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney, formatPercent } from "@/lib/format";
import { growthRows } from "@/lib/growth";

const th = "text-muted px-2 pb-2 text-right font-medium first:pl-0 first:text-left last:pr-0";
const td = "px-2 py-2.5 text-right tabular-nums first:pl-0 first:text-left last:pr-0";

/**
 * "Quanto a bolsa cresceu": 1, 3, 6, 12 e 24 meses e tudo, com o que veio do bolso separado do
 * que os preços fizeram. Só períodos que o histórico cobre.
 */
export function GrowthCard({
  history,
  reload,
  currency,
  hidden,
}: {
  history: Resource<ValueHistory>;
  reload: () => Promise<void>;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const rows = history.kind === "ready" ? growthRows(history.data.points) : [];
  return (
    <Card labelledBy="crescimento">
      <CardHeader
        id="crescimento"
        title="Quanto a bolsa cresceu"
        subtitle="Cresceu = dinheiro novo + valorização. Só a valorização é ganho."
      />
      {history.kind === "loading" && (
        <Pulse label="Carregando o crescimento…" className="bg-mist h-48 rounded-xl" />
      )}
      {history.kind === "error" && (
        <LoadError message={history.message} onRetry={reload} className="bg-mist" />
      )}
      {history.kind === "ready" && rows.length === 0 && (
        <p className="text-muted text-sm">Aparece depois do primeiro mês de histórico.</p>
      )}
      {rows.length > 0 && (
        <div className="@container">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th scope="col" className={th}>
                  Período
                </th>
                <th scope="col" className={th}>
                  Cresceu
                </th>
                <th scope="col" className={`${th} hidden @md:table-cell`}>
                  Dinheiro novo
                </th>
                <th scope="col" className={`${th} hidden @md:table-cell`}>
                  Valorização
                </th>
                <th scope="col" className={`${th} hidden @xl:table-cell`}>
                  Proventos
                </th>
              </tr>
            </thead>
            <tbody className="divide-line divide-y">
              {rows.map((row) => (
                <tr key={row.label}>
                  <th
                    scope="row"
                    className={`${td} font-medium whitespace-nowrap`}
                    title={`desde ${formatDate(row.since)}`}
                  >
                    {row.label}
                  </th>
                  <td className={td}>
                    <SignedMoney amount={row.change} currency={currency} hidden={hidden} />
                    {row.pct !== null && (
                      <span className="text-muted block text-xs">
                        {formatPercent(row.pct, hidden)}
                      </span>
                    )}
                    {/* Em cartão estreito as duas partes descem para cá, em vez de rolar de lado. */}
                    <span className="text-muted block text-xs @md:hidden">
                      dinheiro novo {formatMoney(row.contributed, currency, hidden)}
                    </span>
                    <span className="text-muted block text-xs @md:hidden">
                      valorização {formatMoney(row.appreciation, currency, hidden)}
                    </span>
                  </td>
                  <td className={`${td} hidden @md:table-cell`}>
                    {formatMoney(row.contributed, currency, hidden)}
                  </td>
                  <td className={`${td} hidden @md:table-cell`}>
                    <SignedMoney amount={row.appreciation} currency={currency} hidden={hidden} />
                  </td>
                  <td className={`${td} hidden @xl:table-cell`}>
                    {formatMoney(row.income, currency, hidden)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

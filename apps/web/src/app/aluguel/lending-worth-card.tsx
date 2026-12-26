"use client";

import { AssetLink } from "@/components/asset-link";
import { usePortfolio } from "@/components/portfolio-provider";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { LendingSettlement } from "@/lib/api";
import { formatMoney, formatShare } from "@/lib/format";
import { todayIso } from "@/lib/forms";
import { type LendingWorth, lendingWorth } from "@/lib/lending-worth";

/** "Vale a pena alugar?": por ação, o que o aluguel rendeu em 12 meses e a taxa. */
export function LendingWorthCard({
  items,
  hidden,
}: {
  items: LendingSettlement[];
  hidden: boolean;
}) {
  const { data } = usePortfolio();
  const income = useResource(api.getIncome);
  const events = income.state.kind === "ready" ? income.state.data.events : [];
  const rows = lendingWorth(items, data?.positions ?? [], events, todayIso());
  if (rows.length === 0) return null;
  return (
    <section aria-labelledby="vale-alugar" className={`${CARD} min-w-0`}>
      <div>
        <h2 id="vale-alugar" className={CARD_TITLE}>
          Vale a pena alugar?
        </h2>
        <p className={SUBTITLE}>
          O que cada ação rendeu de aluguel nos últimos 12 meses, já sem o imposto. É uma renda a
          mais: o dividendo volta para você como reembolso.
        </p>
      </div>
      <LendingWorthTable rows={rows} hidden={hidden} />
      {income.state.kind === "error" && (
        <p className="text-muted text-xs">Os reembolsos não carregaram agora.</p>
      )}
    </section>
  );
}

export function LendingWorthTable({ rows, hidden }: { rows: LendingWorth[]; hidden: boolean }) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const ratesOf = ({ low, high }: LendingWorth["rates"]) =>
    low === high ? formatShare(low) : `${formatShare(low)} a ${formatShare(high)}`;
  return (
    <>
      <div
        tabIndex={0}
        role="region"
        aria-label="Aluguel por ação em 12 meses (role para os lados)"
        className="focus-visible:outline-brand overflow-x-auto rounded-lg focus-visible:outline-2"
      >
        <table className="w-full min-w-[38rem] text-sm tabular-nums">
          <thead className="text-muted text-xs">
            <tr>
              <th scope="col" className="py-2 text-left font-medium">
                Ação
              </th>
              {[
                "Aluguel líquido",
                "Do que você tem",
                "Taxa ao ano",
                "Contratos",
                "Proventos reembolsados",
              ].map((name) => (
                <th key={name} scope="col" className="py-2 pl-3 text-right font-medium">
                  {name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {rows.map((row) => (
              <tr key={row.ticker}>
                <th scope="row" className="py-2.5 text-left font-semibold">
                  <AssetLink ticker={row.ticker} />
                </th>
                <td className="py-2.5 pl-3 text-right">{money(row.net)}</td>
                <td className="py-2.5 pl-3 text-right">
                  {row.yieldPct === null ? "—" : formatShare(row.yieldPct, hidden)}
                </td>
                <td className="py-2.5 pl-3 text-right whitespace-nowrap">{ratesOf(row.rates)}</td>
                <td className="py-2.5 pl-3 text-right">{row.contracts}</td>
                <td className="py-2.5 pl-3 text-right">{money(row.reimbursed)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-muted text-xs">
        &quot;Do que você tem&quot; compara o aluguel com o valor de hoje da posição inteira, mesmo
        a parte que não foi emprestada. A taxa é a da nota. Os reembolsos são os que você marcou ou
        importou em Proventos. Não é recomendação de compra ou venda.
      </p>
    </>
  );
}

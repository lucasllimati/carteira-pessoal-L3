import { StatRow } from "@/components/charts/stat-row";
import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { IncomeOverview } from "@/lib/api";
import { formatShare, toChartNumber } from "@/lib/format";
import { incomeDependence } from "@/lib/income-dependence";
import { count } from "@/lib/plural";

/** Se a renda vem de poucos ativos, e quanto cairia sem o maior pagador. */
export function DependenceCard({
  tickers,
  money,
  hidden,
}: {
  tickers: IncomeOverview["tickers"];
  money: (value: string) => string;
  hidden: boolean;
}) {
  const found = incomeDependence(tickers);
  if (!found) return null;
  const [first] = found.top;
  return (
    <section aria-labelledby="dependencia" className={CARD}>
      <div>
        <h2 id="dependencia" className={CARD_TITLE}>
          De quem os seus proventos dependem
        </h2>
        <p className={SUBTITLE}>
          Nos 12 meses fechados. Quanto mais espalhado, menos um corte pesa no seu mês.
        </p>
      </div>
      <StatRow
        stats={[
          {
            label: "Maior pagador",
            value: first.ticker,
            note: hidden ? undefined : `${formatShare(first.pct, hidden)} do total`,
          },
          { label: "Os três maiores", value: formatShare(found.topThreePct, hidden) },
          {
            label: "Metade vem de",
            value: hidden ? "•••••" : count(found.half, "ativo"),
            note: `de ${found.payers} que pagaram`,
          },
          {
            label: `Se ${first.ticker} parar`,
            value: money(found.withoutTop),
            note: `por mês, em vez de ${money(found.perMonth)}`,
          },
        ]}
      />
      {!hidden && (
        <ul className="flex flex-col gap-2.5 text-sm">
          {found.top.map((item) => (
            <li key={item.ticker} className="flex flex-col gap-1">
              <span className="flex justify-between gap-3">
                <span className="font-medium">{item.ticker}</span>
                <span className="text-muted tabular-nums">
                  {money(item.amount)} · {formatShare(item.pct, hidden)}
                </span>
              </span>
              <span aria-hidden="true" className="bg-mist block h-2 rounded-full">
                <span
                  className="bg-series-1 block h-2 rounded-full forced-color-adjust-none"
                  style={{ width: `${toChartNumber(item.pct)}%` }}
                />
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

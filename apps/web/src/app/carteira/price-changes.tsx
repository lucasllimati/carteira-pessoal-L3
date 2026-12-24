import { SignedPercent } from "@/components/finance";
import { Sparkline } from "@/components/sparkline";
import type { AssetPriceTrend, Position } from "@/lib/api";
import { formatDate, formatMoney } from "@/lib/format";
import { periodLabel, trendGapText } from "@/lib/price-trend";

/** Quanto o preço variou hoje, em 7, 30, 60, 90 dias e 12 meses (a janela do preço atual). */
export function PriceChanges({
  position,
  trend,
  days,
}: {
  position: Position;
  trend: AssetPriceTrend | null;
  days: number;
}) {
  return (
    <div className="flex flex-col gap-4">
      {position.market_price !== null && (
        <p className="text-2xl font-semibold tabular-nums">
          {formatMoney(position.market_price, position.currency)}
        </p>
      )}
      {trend && (
        <Sparkline
          points={trend.points}
          change={trend.changes.find((c) => c.days === days)?.change_pct ?? null}
          label={`${position.ticker} em ${periodLabel(days)}`}
          width={320}
          height={72}
        />
      )}
      <table className="w-full text-sm">
        <caption className="sr-only">Variação do preço de {position.ticker} por período</caption>
        <thead className="text-muted border-line border-b text-left">
          <tr>
            <th scope="col" className="py-2 font-medium">
              Período
            </th>
            <th scope="col" className="py-2 text-right font-medium">
              Variação do preço
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          <tr>
            <th scope="row" className="py-2.5 text-left font-normal">
              Hoje
            </th>
            <td className="py-2.5 text-right">
              {position.day_change_pct === null ? (
                <span className="text-muted">sem cotação</span>
              ) : (
                <SignedPercent value={position.day_change_pct} />
              )}
            </td>
          </tr>
          {(trend?.changes ?? []).map((change) => (
            <tr key={change.days}>
              <th scope="row" className="py-2.5 text-left font-normal">
                {periodLabel(change.days)}
                {change.since !== null && (
                  <span className="text-muted block text-xs">desde {formatDate(change.since)}</span>
                )}
              </th>
              <td className="py-2.5 text-right">
                {change.change_pct !== null ? (
                  <SignedPercent value={change.change_pct} />
                ) : (
                  <span className="text-muted">
                    {change.unavailable === null ? "sem dado" : trendGapText(change.unavailable)}
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="text-muted text-xs">
        {trend
          ? `De 7 dias em diante, até o fechamento de ${formatDate(trend.last_date)}. `
          : "O histórico de preços deste ativo não está disponível agora. "}
        É a variação do preço no mercado, sem os proventos.
      </p>
    </div>
  );
}

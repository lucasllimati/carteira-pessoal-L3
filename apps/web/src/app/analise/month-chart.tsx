import { SignedPercent } from "@/components/finance";
import { Sparkline } from "@/components/sparkline";
import type { AssetPriceRanges } from "@/lib/api";

/** O caminho do preço em 30 dias, com a variação escrita ao lado. Sem fechamentos, nada. */
export function MonthChart({ item }: { item: AssetPriceRanges | undefined }) {
  if (!item || (item.month_change_pct === null && item.month_points.length < 2)) return null;
  return (
    <span className="inline-flex items-center gap-2 text-xs tabular-nums">
      <Sparkline
        points={item.month_points}
        change={item.month_change_pct}
        label={`${item.ticker} em 30 dias`}
      />
      {item.month_change_pct !== null && (
        <SignedPercent value={item.month_change_pct} suffix="em 30 dias" />
      )}
    </span>
  );
}

import { SignedPercent } from "@/components/finance";
import { Sparkline } from "@/components/sparkline";
import type { AssetPriceRanges } from "@/lib/api";
import { todayIso } from "@/lib/forms";
import { periodName, pointsOf, windowOf, type Period } from "@/lib/price-range";

/** O caminho do preço no período, com a variação escrita ao lado. Sem fechamentos, nada. */
export function PeriodChart({
  item,
  period,
}: {
  item: AssetPriceRanges | undefined;
  period: Period;
}) {
  if (!item) return null;
  const change = windowOf(item, period)?.change_pct ?? null;
  const points = pointsOf(item, period, todayIso());
  if (change === null && points.length < 2) return null;
  const label = `em ${periodName(period)}`;
  return (
    <span className="inline-flex items-center gap-2 text-xs tabular-nums">
      <Sparkline points={points} change={change} label={`${item.ticker} ${label}`} />
      {change !== null && <SignedPercent value={change} suffix={label} />}
    </span>
  );
}

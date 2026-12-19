import type { HoldingNet } from "@/lib/api";
import { formatMoney, type CurrencyCode } from "@/lib/format";

/** Líquido estimado de um resgate total na data, com o IR e o IOF (caso rf-001). */
export function NetEstimateRow({
  label,
  net,
  currency,
  hidden,
}: {
  label: string;
  net: HoldingNet;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  const taxes = [`IR ${money(net.income_tax)}`];
  if (net.iof !== "0.00") taxes.push(`IOF ${money(net.iof)}`);
  return (
    <div className="flex flex-wrap items-baseline justify-between gap-x-3">
      <dt className="text-muted">{label}</dt>
      <dd className="text-right tabular-nums">
        <span className="font-semibold">{money(net.net)}</span>
        <span className="text-muted block text-xs">{taxes.join(" · ")} retidos</span>
      </dd>
    </div>
  );
}

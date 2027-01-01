import { toChartNumber } from "@/lib/format";
import { type IncomeMonth, MONTH_SERIES } from "@/lib/income-month";

const PARTS = ["received", "sure", "guess"] as const;

/** Recebido, confirmado e projeção do mês numa barra só, com o total esperado. */
export function IncomeMonthSum({
  month,
  money,
  hidden,
}: {
  month: IncomeMonth;
  money: (value: string) => string;
  hidden: boolean;
}) {
  const whole = toChartNumber(month.total);
  return (
    <div className="flex flex-col gap-2">
      {/* Oculto: a largura das partes contaria a proporção. */}
      {!hidden && whole > 0 && (
        <div aria-hidden="true" className="bg-mist flex h-3 gap-0.5 overflow-hidden rounded-full">
          {PARTS.map((part) => (
            <span
              key={part}
              className={`box-border forced-color-adjust-none ${month[part] === "0.00" ? "hidden" : MONTH_SERIES[part].colorClass}`}
              style={{ width: `${(toChartNumber(month[part]) / whole) * 100}%` }}
            />
          ))}
        </div>
      )}
      <dl className="grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        {PARTS.map((part) => (
          <div key={part}>
            <dt className="text-muted flex items-center gap-1.5">
              <span
                aria-hidden="true"
                className={`size-2.5 shrink-0 rounded-sm forced-color-adjust-none ${MONTH_SERIES[part].colorClass}`}
              />
              {MONTH_SERIES[part].name}
            </dt>
            <dd className="font-semibold tabular-nums">{money(month[part])}</dd>
          </div>
        ))}
        <div>
          <dt className="text-muted">Esperado no mês</dt>
          <dd className="font-semibold tabular-nums">{money(month.total)}</dd>
        </div>
      </dl>
    </div>
  );
}

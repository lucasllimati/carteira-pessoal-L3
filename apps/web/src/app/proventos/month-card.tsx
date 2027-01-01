import { IncomeMonthSum } from "@/components/income-month-sum";
import { ROW_LINK } from "@/components/ui";
import { formatDate, formatMonthLong } from "@/lib/format";
import type { IncomeMonth, MonthAsset } from "@/lib/income-month";
import { count } from "@/lib/plural";

const NOTHING = "0.00";

/**
 * O mês em curso, dentro de "O que você recebeu e o que esperar": o que caiu, o que já tem data
 * e valor e a projeção do que falta, por ativo.
 */
export function MonthPanel({
  month,
  today,
  money,
  hidden,
  onAnnounced,
}: {
  month: IncomeMonth;
  today: string;
  money: (value: string) => string;
  hidden: boolean;
  /** Abre o registro já com o ativo, para lançar o valor anunciado. */
  onAnnounced: (ticker: string) => void;
}) {
  if (month.assets.length === 0) return null;
  const note = (asset: MonthAsset) =>
    [
      asset.received !== NOTHING && `caiu ${money(asset.received)}`,
      asset.sure !== NOTHING &&
        `confirmado ${money(asset.sure)}${asset.days.length > 0 ? `, em ${asset.days.map(formatDate).join(" e ")}` : ""}`,
      asset.guess !== NOTHING &&
        `projeção ${money(asset.guess)}${asset.why ? ` (${asset.why})` : ""}`,
    ]
      .filter(Boolean)
      .join(" · ");
  return (
    <section
      aria-labelledby="proventos-do-mes"
      className="bg-mist/50 flex flex-col gap-3 rounded-xl p-4"
    >
      <div>
        <h3 id="proventos-do-mes" className="font-semibold">
          O que esperar em {formatMonthLong(today.slice(0, 7))}
        </h3>
        <p className="text-muted text-xs">
          Confirmado já tem data e valor. Projeção é o que cada ativo costuma pagar neste mês, e dá
          lugar ao valor real quando ele é anunciado.
        </p>
      </div>
      <IncomeMonthSum month={month} money={money} hidden={hidden} />
      <details className="group">
        <summary className="focus-visible:outline-brand text-brand min-h-11 cursor-pointer py-2 text-sm font-medium focus-visible:outline-2">
          Ver por ativo ({count(month.assets.length, "ativo")})
        </summary>
        <ul className="divide-line divide-y text-sm">
          {month.assets.map((asset) => (
            <li
              key={asset.ticker}
              className="flex flex-wrap items-center justify-between gap-x-3 py-2"
            >
              <span className="min-w-0 flex-1 basis-48">
                <span className="font-medium">{asset.ticker}</span>
                <span className="text-muted block text-xs">{note(asset)}</span>
              </span>
              <span className="font-semibold tabular-nums">{money(asset.total)}</span>
              {asset.guess !== NOTHING && (
                <button
                  type="button"
                  onClick={() => onAnnounced(asset.ticker)}
                  aria-label={`Lançar o valor anunciado de ${asset.ticker}`}
                  className={ROW_LINK}
                >
                  Já anunciou?
                </button>
              )}
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

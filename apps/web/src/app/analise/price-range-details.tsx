import type { AssetPriceRanges, PriceWindow } from "@/lib/api";
import type { CurrencyCode } from "@/lib/format";
import { formatDate, formatMoney } from "@/lib/format";
import { count } from "@/lib/plural";
import { periodName, unavailableText } from "@/lib/price-range";

const CELL = "px-2 py-1.5 align-top";

function WindowRow({
  window,
  currency,
  hidden,
}: {
  window: PriceWindow;
  currency: CurrencyCode;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, currency, hidden);
  return (
    <tr>
      <th scope="row" className={`${CELL} text-left font-medium`}>
        {periodName(window.days)}
        {window.unavailable === null && (
          <span className="text-muted block font-normal">
            {count(window.sessions, "pregão", "pregões")}
          </span>
        )}
      </th>
      {window.unavailable !== null ||
      window.average === null ||
      window.low === null ||
      window.high === null ? (
        <td colSpan={3} className={`${CELL} text-muted`}>
          {unavailableText(window.unavailable ?? "no_data", window.days)}
        </td>
      ) : (
        <>
          <td className={`${CELL} text-right tabular-nums`}>{money(window.average)}</td>
          <td className={`${CELL} text-right tabular-nums`}>
            {money(window.low)}
            {window.low_date && (
              <span className="text-muted block">{formatDate(window.low_date)}</span>
            )}
          </td>
          <td className={`${CELL} text-right tabular-nums`}>
            {money(window.high)}
            {window.high_date && (
              <span className="text-muted block">{formatDate(window.high_date)}</span>
            )}
          </td>
        </>
      )}
    </tr>
  );
}

/**
 * Todos os períodos de um ativo (30 dias a 12 meses): média, mínima e máxima com a data
 * de cada extremo. Fica fechado: a frase do período escolhido já responde o dia a dia.
 */
export function PriceRangeDetails({
  item,
  currency,
  hidden,
  ticker,
}: {
  item: AssetPriceRanges;
  currency: CurrencyCode;
  hidden: boolean;
  ticker: string;
}) {
  return (
    <details className="text-xs">
      <summary className="text-brand focus-visible:outline-brand inline-flex min-h-11 cursor-pointer items-center rounded-sm font-semibold hover:underline focus-visible:outline-2">
        Ver todos os períodos
        <span className="sr-only"> de {ticker}</span>
      </summary>
      <div
        role="region"
        tabIndex={0}
        aria-label={`Faixa de preço de ${ticker} por período`}
        className="border-line focus-visible:outline-brand overflow-x-auto rounded-xl border focus-visible:outline-2"
      >
        <table className="w-full">
          <caption className="sr-only">
            Média, mínima e máxima dos fechamentos de {ticker} em cada período
          </caption>
          <thead className="bg-mist text-muted text-left">
            <tr>
              <th scope="col" className={CELL}>
                Período
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Média
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Mínima
              </th>
              <th scope="col" className={`${CELL} text-right`}>
                Máxima
              </th>
            </tr>
          </thead>
          <tbody className="divide-line divide-y">
            {item.windows.map((window) => (
              <WindowRow key={window.days} window={window} currency={currency} hidden={hidden} />
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}

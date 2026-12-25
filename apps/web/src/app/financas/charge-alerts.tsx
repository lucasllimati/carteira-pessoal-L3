import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import type { FinanceSuggestions, PriceRise, RepeatedCharge, YearFees } from "@/lib/api";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import { suggestionName } from "@/lib/finance";
import { formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";

/** Quando o servidor está ocupado, as abas abrem sem sugestões. */
export const NO_SUGGESTIONS: FinanceSuggestions = {
  recurring: [],
  rules: [],
  price_rises: [],
  repeated: [],
  fees: { year: 0, fees: "0.00", iof: "0.00", count: 0 },
};

const dayList = new Intl.ListFormat("pt-BR", { type: "conjunction" });

/** "nos dias 5 e 9", ou "no dia 5" quando foi tudo no mesmo dia. */
function daysText(days: number[]): string {
  const distinct = [...new Set(days)].map(String);
  return distinct.length === 1 ? `no dia ${distinct[0]}` : `nos dias ${dayList.format(distinct)}`;
}

/** Cobranças que ficaram mais caras ou vieram repetidas (ideia B4); some quando não há. */
export function ChargeAlerts({
  rises,
  repeated,
  hidden,
}: {
  rises: PriceRise[];
  repeated: RepeatedCharge[];
  hidden: boolean;
}) {
  if (rises.length + repeated.length === 0) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby="fin-charges" className={CARD}>
      <div>
        <h2 id="fin-charges" className={CARD_TITLE}>
          Cobranças para conferir
        </h2>
        <p className={SUBTITLE}>Pelo seu histórico. Pode estar tudo certo: confira na fatura.</p>
      </div>
      <ul className="divide-line flex flex-col divide-y text-sm">
        {repeated.map((item) => (
          <li key={`${item.month}-${item.pattern}-${item.amount}`} className="py-2.5">
            <p className="font-medium">
              {suggestionName(item.pattern)}: {count(item.count, "cobrança")} de{" "}
              {money(item.amount)}
            </p>
            <p className="text-muted">
              Em {formatMonthLong(item.month)}, {daysText(item.days)}
              {item.refunded > 0 && `, já sem ${count(item.refunded, "estornada")}`}. Costuma vir
              uma vez só.
            </p>
          </li>
        ))}
        {rises.map((item) => (
          <li key={item.pattern} className="py-2.5">
            <p className="font-medium">
              {suggestionName(item.pattern)} ficou {money(subtractMoney(item.amount, item.usual))}{" "}
              mais caro
            </p>
            <p className="text-muted">
              Veio {money(item.amount)} em {formatMonthLong(item.month)};{" "}
              {item.every_months === 12 ? "no ano anterior foi" : "antes custava em média"}{" "}
              {money(item.usual)}.
            </p>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Quanto foi em tarifas bancárias e IOF no ano. */
export function YearFeesNote({ fees, hidden }: { fees: YearFees; hidden: boolean }) {
  if (fees.count === 0) return null;
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <section aria-labelledby="fin-fees" className={CARD}>
      <div>
        <h2 id="fin-fees" className={CARD_TITLE}>
          Tarifas e IOF em {fees.year}
        </h2>
        <p className={SUBTITLE}>
          {count(fees.count, "lançamento")} com tarifa, anuidade de cartão ou IOF no texto, já sem o
          que foi estornado.
        </p>
      </div>
      <p className="text-xl font-semibold tabular-nums">{money(sumMoney([fees.fees, fees.iof]))}</p>
      <p className="text-muted text-sm">
        {money(fees.fees)} em tarifas e {money(fees.iof)} em IOF.
      </p>
    </section>
  );
}

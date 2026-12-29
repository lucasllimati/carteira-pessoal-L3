import { ValueDetails } from "@/components/value-details";
import type { IncomeGroup } from "@/lib/api";
import { divideMoney } from "@/lib/decimal";
import { type CurrencyCode, formatMoney, formatMonth, formatPerUnit } from "@/lib/format";
import type { PaidAsset } from "@/lib/income-paid";
import { count } from "@/lib/plural";

type Props = {
  group: IncomeGroup;
  paid: PaidAsset;
  /** Meses do período escolhido, inclusive os sem provento. */
  months: number;
  currency: CurrencyCode;
};

/** Um valor da linha do ativo; passar o mouse ou tocar mostra tudo o que entrou na conta. */
export function PaidValue({
  value,
  name,
  hidden,
  ...account
}: Omit<Props, "paid"> & {
  paid: PaidAsset | undefined;
  value: string;
  name: string;
  hidden: boolean;
}) {
  const { group, paid } = account;
  if (hidden || !paid) return value;
  return (
    <ValueDetails label={`a conta de ${name} de ${group.key}`} value={value}>
      <PaidAccount {...account} paid={paid} />
    </ValueDetails>
  );
}

export function PaidAccount({ group, paid, months, currency }: Props) {
  const money = (value: string) => formatMoney(value, currency);
  const unit = (value: string) => formatPerUnit(value, currency);
  const withIncome = paid.months.length;
  const stats = paid.unit;
  return (
    <div className="flex flex-col gap-3 tabular-nums">
      <p className="font-semibold">{group.key} · o que entrou na conta</p>
      <dl className="flex flex-col gap-2 text-xs">
        <Fact
          name="Média por mês"
          value={money(group.monthly_average)}
          note={`${money(group.total)} ÷ ${count(months, "mês", "meses")} do período, inclusive os sem provento`}
        />
        {withIncome < months && (
          <Fact
            name="Média de quando pagou"
            value={money(divideMoney(group.total, withIncome))}
            note={`${money(group.total)} ÷ ${count(withIncome, "mês", "meses")} com provento`}
          />
        )}
        {stats && (
          <>
            <Fact
              name="Média por cota"
              value={unit(stats.average)}
              note={`soma do por cota ÷ ${count(stats.count, "mês", "meses")} com provento`}
            />
            <Fact
              name="Menor e maior por cota"
              value={`${unit(stats.min.unit)} e ${unit(stats.max.unit)}`}
              note={`${formatMonth(stats.min.month)} e ${formatMonth(stats.max.month)}`}
            />
          </>
        )}
      </dl>
      <table className="w-full text-xs">
        <thead className="text-muted">
          <tr>
            <th scope="col" className="py-1 text-left font-medium">
              Mês
            </th>
            <th scope="col" className="py-1 text-right font-medium">
              Por cota
            </th>
            <th scope="col" className="py-1 text-right font-medium">
              Recebido
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          {paid.months.map((item) => (
            <tr key={item.month}>
              <th scope="row" className="py-1 text-left font-medium">
                {formatMonth(item.month)}
                {item.estimated && <span className="text-muted font-normal"> · estimado</span>}
              </th>
              <td className="py-1 text-right">{item.unit === null ? "–" : unit(item.unit)}</td>
              <td className="py-1 text-right">{money(item.amount)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot className="border-line border-t font-semibold">
          <tr>
            <th scope="row" colSpan={2} className="py-1 text-left">
              Total
            </th>
            <td className="py-1 text-right">{money(group.total)}</td>
          </tr>
        </tfoot>
      </table>
      <p className="text-muted text-xs">
        O valor por cota já vem sem imposto e em cotas de hoje: comprar mais não muda ele.
        {paid.months.some((item) => item.unit === null) &&
          " O traço é um mês em que não se sabe quantas cotas havia, ou só de recibo de subscrição."}
      </p>
    </div>
  );
}

function Fact({ name, value, note }: { name: string; value: string; note: string }) {
  return (
    <div>
      <dt className="flex justify-between gap-3">
        {name}
        <span className="font-semibold">{value}</span>
      </dt>
      <dd className="text-muted">{note}</dd>
    </div>
  );
}

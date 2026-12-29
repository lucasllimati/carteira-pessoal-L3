import { ValueDetails } from "@/components/value-details";
import {
  type CurrencyCode,
  formatMoney,
  formatMonth,
  formatPerUnit,
  formatQuantity,
} from "@/lib/format";
import {
  type AccountColumn,
  accountLines,
  type AccountLine,
  type AssetOutlook,
  NOTHING,
  unitRange,
} from "@/lib/income-projection";

const COLUMNS: Record<AccountColumn, { name: string; rule: string }> = {
  confirmed: {
    name: "Confirmado",
    rule: "Já lançado com data futura, ou a data com já passou.",
  },
  announced: { name: "Anunciado", rule: "A empresa ou o fundo já anunciou o valor." },
  projected: {
    name: "Projetado",
    rule: "A parte da projeção normal que ainda não foi confirmada nem anunciada.",
  },
  expected: {
    name: "Total normal",
    rule: "O que já é certo e, no resto, o que cada cota costuma pagar, quase sempre o valor do mesmo mês do ano passado.",
  },
  low: {
    name: "Total pessimista",
    rule: "O que já é certo e, no resto, o menor valor que cada cota pagou num mês nos últimos 3 anos.",
  },
};

type Props = { asset: AssetOutlook; column: AccountColumn; currency: CurrencyCode };

/** Um valor da tabela com o por cota usado embaixo; passar o mouse ou tocar abre a conta. */
export function AccountValue({ hidden, ...props }: Props & { hidden: boolean }) {
  const { asset, column, currency } = props;
  const value = asset[column];
  if (value === NOTHING) return <span className="text-muted">–</span>;
  if (hidden) return formatMoney(value, currency, hidden);
  const range = unitRange(accountLines(asset, column));
  return (
    <>
      <ValueDetails
        label={`a conta de ${COLUMNS[column].name.toLowerCase()} de ${asset.ticker}`}
        value={formatMoney(value, currency)}
      >
        <Account {...props} />
      </ValueDetails>
      {range && (
        <span className="text-muted block text-xs font-normal">
          {range.count > 1 && `${range.count} × `}
          {formatPerUnit(range.min, currency)}
          {range.min !== range.max && ` a ${formatPerUnit(range.max, currency)}`} por cota
        </span>
      )}
    </>
  );
}

/** A conta aberta: cotas de hoje × o valor por cota de cada mês, e de onde ele saiu. */
export function Account({ asset, column, currency }: Props) {
  const lines = accountLines(asset, column);
  const { name, rule } = COLUMNS[column];
  const [first] = lines;
  // A mesma explicação em todos os meses aparece uma vez só.
  const same = lines.length > 1 && lines.every((line) => line.why === first.why);
  const projected = lines.some((line) => line.unit !== null);
  const money = (value: string) => formatMoney(value, currency);
  const noteOf = ({ why, less }: AccountLine) =>
    [!same && why, less && `menos ${money(less)} que já caiu ou já é certo`]
      .filter(Boolean)
      .join("; ");
  const notes = lines.some((line) => noteOf(line) !== "");
  return (
    <div className="flex flex-col gap-2 tabular-nums">
      <p className="font-semibold">
        {asset.ticker} · {name}
      </p>
      <p className="text-muted text-xs">{rule}</p>
      {projected && (
        <p className="text-xs">
          Conta: {formatQuantity(asset.quantity)} {asset.quantity === "1" ? "cota" : "cotas"} de
          hoje × valor por cota.
          {same && first.why && ` Cada mês: ${first.why}.`}
        </p>
      )}
      <table className="w-full text-xs">
        <thead className="text-muted">
          <tr>
            <th scope="col" className="py-1 text-left font-medium">
              Mês
            </th>
            {notes && (
              <th scope="col" className="py-1 text-left font-medium">
                De onde saiu
              </th>
            )}
            {projected && (
              <th scope="col" className="py-1 text-right font-medium">
                Por cota
              </th>
            )}
            <th scope="col" className="py-1 text-right font-medium">
              Valor
            </th>
          </tr>
        </thead>
        <tbody className="divide-line divide-y">
          {lines.map((line) => (
            <tr key={line.month}>
              <th scope="row" className="py-1 pr-2 text-left align-top font-medium">
                {formatMonth(line.month)}
              </th>
              {notes && (
                <td className="text-muted py-1 pr-2 text-left align-top">{noteOf(line)}</td>
              )}
              {projected && (
                <td className="py-1 text-right align-top">
                  {line.unit === null ? "–" : formatPerUnit(line.unit, currency)}
                </td>
              )}
              <td className="py-1 pl-2 text-right align-top">{money(line.amount)}</td>
            </tr>
          ))}
        </tbody>
        {lines.length > 1 && (
          <tfoot className="border-line border-t font-semibold">
            <tr>
              <th
                scope="row"
                colSpan={1 + Number(notes) + Number(projected)}
                className="py-1 text-left"
              >
                Soma de {lines.length} meses
              </th>
              <td className="py-1 pl-2 text-right">{money(asset[column])}</td>
            </tr>
          </tfoot>
        )}
      </table>
    </div>
  );
}

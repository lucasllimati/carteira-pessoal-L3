import { TermHint } from "@/components/term-hint";
import { KIND_LABEL } from "@/components/income-form";
import type * as api from "@/lib/api";
import { formatDate, formatMoney, formatPrice, formatQuantity } from "@/lib/format";

const MAX_ANNOUNCED = 8;

/**
 * Anunciados na B3 e ainda não pagos, guardados na última busca. Antes da data com, o
 * líquido pela quantidade de hoje; depois dela, o valor espera uma nova busca. Não
 * entra em nenhum total. Oculto: sem quantidade nem valor (o valor por ação é público).
 */
export function AnnouncedList({
  items,
  hidden,
}: {
  items: api.IncomeAnnounced[];
  hidden: boolean;
}) {
  if (items.length === 0) return null;
  return (
    <div className="flex flex-col gap-2">
      <h3 className="font-semibold">Anunciados na B3</h3>
      <p className="text-muted text-sm">
        Quem tiver o ativo no fim da data com <TermHint term="Data com" /> recebe. O valor é uma
        estimativa pela quantidade de hoje e fica fora dos totais.
      </p>
      <ul className="divide-line divide-y text-sm">
        {items.slice(0, MAX_ANNOUNCED).map((a) => (
          <li
            key={`${a.ticker}|${a.kind}|${a.com_date}|${a.pay_date}|${a.rate}`}
            className="flex flex-wrap items-baseline justify-between gap-x-3 py-2"
          >
            <span>
              <span className="font-medium">{a.ticker}</span>
              <span className="text-muted"> {KIND_LABEL[a.kind]}</span>
            </span>
            <span className="tabular-nums">
              {a.amount === null ? (
                <span className="text-muted">busque de novo para estimar</span>
              ) : (
                <>cerca de {formatMoney(a.amount, "BRL", hidden)}</>
              )}
            </span>
            <span className="text-muted w-full text-xs tabular-nums">
              data com {formatDate(a.com_date)}, pagamento {formatDate(a.pay_date)},{" "}
              {formatPrice(a.rate, "BRL")} brutos por unidade
              {a.quantity !== null && <> × {formatQuantity(a.quantity, hidden)}</>}
            </span>
          </li>
        ))}
      </ul>
      {items.length > MAX_ANNOUNCED && (
        <p className="text-muted text-xs">
          E mais {items.length - MAX_ANNOUNCED} com pagamento depois destes.
        </p>
      )}
    </div>
  );
}

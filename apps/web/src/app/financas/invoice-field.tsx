import { FIELD, LABEL } from "@/components/ui";
import { type CardDays, invoiceMonth, type InvoiceShift, mayShift } from "@/lib/card-invoice";
import { shiftMonth } from "@/lib/finance";
import { formatMonthLong } from "@/lib/format";

/** A fatura da compra no cartão: a do fechamento, que a pessoa pode trocar pela vizinha. */
export function InvoiceField({
  posted,
  days,
  value,
  onChange,
}: {
  posted: string;
  days: CardDays;
  value: InvoiceShift;
  onChange: (value: InvoiceShift) => void;
}) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(posted)) return null;
  const own = invoiceMonth(posted, days);
  const near = mayShift(posted, days);
  return (
    <div className="flex flex-col gap-2">
      <label className={LABEL}>
        Paga na fatura que vence em
        <select
          value={value}
          onChange={(e) => onChange(e.target.value as InvoiceShift)}
          className={FIELD}
        >
          <option value="0">{formatMonthLong(own)} (automático)</option>
          <option value="1">{formatMonthLong(shiftMonth(own, 1))} (a seguinte)</option>
          <option value="-1">{formatMonthLong(shiftMonth(own, -1))} (a anterior)</option>
        </select>
      </label>
      <p className="text-muted text-sm">
        {near === null
          ? `O cartão fecha no dia ${days.closing_day}. O gasto conta no mês da compra; o dinheiro só sai quando a fatura vence.`
          : `Compra perto do fechamento (dia ${days.closing_day}): às vezes o banco a põe na fatura ${near === "1" ? "seguinte" : "anterior"}. Confira no app do banco e troque aqui se for o caso.`}
      </p>
    </div>
  );
}

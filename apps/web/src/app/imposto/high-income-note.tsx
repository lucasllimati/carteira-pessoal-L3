import type { IrpfHighIncome } from "@/lib/api";
import { formatMoney, formatShare } from "@/lib/format";
import { monthTitle } from "@/lib/tax";

const CHECK = "Confira com um contador; regras podem mudar.";

/** Avisos da Lei 15.270/2025 (dúvida 2, caso altas-rendas-001). Nada aparece sem aviso. */
export function HighIncomeNote({ data, hidden }: { data: IrpfHighIncome; hidden: boolean }) {
  const { withholding, minimum_tax: tax } = data;
  if (withholding.length === 0 && tax === null) return null;
  return (
    <div className="border-line flex flex-col gap-2 border-t pt-3 text-sm">
      <h3 className="font-semibold">Altas rendas (Lei 15.270/2025)</h3>
      {withholding.length > 0 && (
        <>
          <p className="text-muted">
            Desde 2026, quando a mesma empresa paga mais de R$ 50 mil de dividendos no mês, ela
            retém 10% sobre o total. Dividendos de lucros até 2025, aprovados até 31/12/2025, ficam
            de fora: confira no informe de rendimentos da empresa.
          </p>
          <ul className="flex flex-col gap-1">
            {withholding.map((item) => (
              <li key={`${item.payer}-${item.month}`}>
                <strong>{item.payer}</strong>, {monthTitle(item.month.slice(0, 7)).toLowerCase()}:{" "}
                {formatMoney(item.total, "BRL", hidden)} em dividendos, retenção estimada de{" "}
                {formatMoney(item.withholding, "BRL", hidden)}.
              </li>
            ))}
          </ul>
        </>
      )}
      {tax !== null && (
        <p>
          Só os dividendos, o JCP e os ganhos em bolsa desta carteira já somam{" "}
          {formatMoney(tax.base, "BRL", hidden)}, acima de{" "}
          {formatMoney(tax.threshold, "BRL", hidden)} no ano. Pode haver a tributação mínima (IRPFM)
          no ajuste anual, com alíquota de pelo menos {formatShare(tax.rate, hidden)} (até 10%)
          sobre a renda total, inclusive a de fora da carteira. Descontam o imposto já pago e o
          redutor do imposto pago pela empresa; dividendos de lucros até 2025, aprovados até
          31/12/2025, ficam de fora da base.
        </p>
      )}
      <p className="text-muted text-xs">{CHECK}</p>
    </div>
  );
}

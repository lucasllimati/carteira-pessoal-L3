import type { MonthlyTax } from "./api";
import { darfsByStatus } from "./tax";
import { formatDate, formatMonthLong } from "./format";
import { count } from "./plural";

export type TaxStep = {
  title: string;
  hint: string;
  /** `null`: neste mês não há o que fazer neste passo. */
  done: boolean | null;
  href?: string;
};

/** O mês anterior a uma data ("2026-01-10" → "2025-12"). */
export function previousMonth(today: string): string {
  const [year, month] = today.split("-").map(Number) as [number, number];
  return month === 1 ? `${year - 1}-12` : `${year}-${String(month - 1).padStart(2, "0")}`;
}

/**
 * O passo a passo do imposto da bolsa no mês: lançar as vendas do mês que fechou, conferir o
 * que falta de custo e pagar a guia. Só lê a apuração; nenhuma regra fiscal mora aqui.
 */
export function taxSteps(data: Pick<MonthlyTax, "months" | "cost_gaps" | "today">): TaxStep[] {
  const month = previousMonth(data.today);
  const name = formatMonthLong(month);
  const sold = data.months.some((m) => m.month === month);
  const gaps = data.cost_gaps.length;
  const { upcoming, past } = darfsByStatus(data.months, data.today);
  const late = past.length;
  const next = upcoming[0];
  return [
    {
      title: `Lançar as compras e vendas de ${name}`,
      hint: sold
        ? "Há vendas lançadas nesse mês. Vendeu algo mais? Importe o extrato de novo."
        : "Nenhuma venda lançada nesse mês. Se vendeu algo, importe o extrato.",
      done: sold ? true : null,
      href: "/importar",
    },
    {
      title: "Conferir o custo do que foi vendido",
      hint:
        gaps === 0
          ? "Todos os custos estão informados."
          : `${count(gaps, "ativo")} com custo a informar.`,
      done: gaps === 0,
      href: gaps === 0 ? undefined : "/lancamentos#eventos",
    },
    {
      title: "Pagar a guia (DARF)",
      hint:
        late > 0
          ? `${count(late, "guia venceu", "guias venceram")} sem pagamento informado.`
          : next
            ? `A de ${formatMonthLong(next.month)} vence em ${formatDate(next.due_date as string)}.`
            : "Nenhuma guia a pagar.",
      done: late > 0 || next ? false : null,
      href: late > 0 || next ? "#darf" : undefined,
    },
  ];
}

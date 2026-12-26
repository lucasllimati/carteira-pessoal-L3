/**
 * Do salário ao investimento: quanto entrou, para onde foi e quanto virou patrimônio, no mês
 * ou no ano. Tudo em reais, contas em centavos (`decimal.ts`).
 */
import type { SpendingHistory } from "./api";
import { percentOf, subtractMoney, sumMoney, toCents } from "./decimal";
import type { FinanceMonthFlow } from "./finance";

const SHOWN = 4;
const ZERO = BigInt(0);

export type FlowPart = {
  key: string;
  label: string;
  total: string;
  /** % do que entrou; `null` sem entrada. */
  share: string | null;
};

export type MoneyFlow = {
  income: string;
  /** As maiores categorias e "Outros gastos" (só "Gastos" sem nenhuma), que fecha com o total. */
  spent: FlowPart[];
  /** Dinheiro novo nos investimentos; `null` sem aporte (ou se saiu mais do que entrou). */
  invested: FlowPart | null;
  /** O que não foi gasto nem investido; negativo = veio de dinheiro que já existia. */
  kept: FlowPart;
};

export function moneyFlow(input: {
  income: string;
  expense: string;
  categories: { key: string; label: string; total: string }[];
  /** O aporte do período; `null` quando não é comparável (outra carteira) ou não chegou. */
  invested: string | null;
}): MoneyFlow {
  const part = (key: string, label: string, total: string): FlowPart => ({
    key,
    label,
    total,
    share: percentOf(total, input.income),
  });
  const top = input.categories
    .filter((c) => c.key !== "none" && toCents(c.total) > ZERO)
    .sort((a, b) => Number(toCents(b.total) - toCents(a.total)))
    .slice(0, SHOWN);
  const rest = subtractMoney(input.expense, sumMoney(top.map((c) => c.total)));
  const invested =
    input.invested !== null && toCents(input.invested) > ZERO ? input.invested : null;
  const kept = subtractMoney(subtractMoney(input.income, input.expense), invested ?? "0.00");
  return {
    income: input.income,
    spent: [
      ...top.map((c) => part(c.key, c.label, c.total)),
      ...(toCents(rest) === ZERO
        ? []
        : [part("rest", top.length === 0 ? "Gastos" : "Outros gastos", rest)]),
    ],
    invested: invested === null ? null : part("invested", "Virou investimento", invested),
    kept: part("kept", toCents(kept) < ZERO ? "Veio do que você já tinha" : "Ficou na conta", kept),
  };
}

/** Os meses do ano de `month`, até ele: entradas, gastos, categorias e aporte somados. */
export function yearSoFar(input: {
  month: string;
  flows: FinanceMonthFlow[];
  history: SpendingHistory;
  contribution: { month: string; done: string }[];
  name: (categoryId: string | null) => string;
}): { months: number; flow: Parameters<typeof moneyFlow>[0] } {
  const inYear = (month: string) =>
    month.slice(0, 4) === input.month.slice(0, 4) && month <= input.month;
  const flows = input.flows.filter((f) => f.currency === "BRL" && inYear(f.month));
  return {
    months: flows.filter((f) => toCents(f.income) !== ZERO || toCents(f.expense) !== ZERO).length,
    flow: {
      income: sumMoney(flows.map((f) => f.income)),
      expense: sumMoney(flows.map((f) => f.expense)),
      categories: input.history.rows.map((row) => ({
        key: row.category_id ?? "none",
        label: input.name(row.category_id),
        total: sumMoney(row.values.filter((_, i) => inYear(input.history.months[i]))),
      })),
      invested: sumMoney(input.contribution.filter((c) => inYear(c.month)).map((c) => c.done)),
    },
  };
}

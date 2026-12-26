/**
 * "E se os proventos pagassem mais uma conta?": quanto falta investir e em quanto tempo. É uma
 * simulação (o rendimento de hoje se repete, sem inflação nem valorização): por isso conta em
 * `number`, e o resultado sai arredondado para cima.
 */
import { type Bill, coveredBills } from "./fixed-costs";
import { sumMoney, toCents } from "./decimal";

export type IncomeGoal = {
  /** Renda por mês para pagar a conta e as mais baratas que ela. */
  needed: string;
  /** Quanto falta de renda por mês. */
  missing: string;
  /** Quanto falta investir, em reais inteiros. */
  capital: number;
  /** Meses até lá, guardando todo mês e reinvestindo os proventos; `null` = mais de 100 anos. */
  months: number | null;
};

const MAX_MONTHS = 1200;
const reais = (value: string) => Number(toCents(value)) / 100;

/** `yearlyPct`: rendimento por ano ("8.50" = 8,5%). `null` se já paga ou sem rendimento. */
export function incomeGoal(input: {
  bills: Bill[];
  billId: string;
  perMonth: string;
  yearlyPct: string;
  saving: string;
}): IncomeGoal | null {
  const rows = coveredBills(input.bills, input.perMonth);
  const index = rows.findIndex((row) => row.id === input.billId);
  const monthly = Number(input.yearlyPct) / 100 / 12;
  if (index < 0 || rows[index].state === "paid" || !(monthly > 0)) return null;
  const needed = sumMoney(rows.slice(0, index + 1).map((row) => row.amount));
  const gap = reais(needed) - reais(input.perMonth);
  const target = reais(needed) / monthly;
  let invested = reais(input.perMonth) / monthly;
  let months = 0;
  while (invested < target - 0.005 && months < MAX_MONTHS) {
    invested += reais(input.saving) + invested * monthly;
    months += 1;
  }
  return {
    needed,
    missing: gap.toFixed(2),
    capital: Math.ceil(gap / monthly - 0.005),
    months: invested < target - 0.005 ? null : months,
  };
}

/** "3 anos e 2 meses", "8 meses". */
export function monthsText(months: number): string {
  const years = Math.floor(months / 12);
  const rest = months % 12;
  const y = years === 0 ? "" : years === 1 ? "1 ano" : `${years} anos`;
  const m = rest === 0 ? "" : rest === 1 ? "1 mês" : `${rest} meses`;
  return [y, m].filter(Boolean).join(" e ") || "menos de 1 mês";
}

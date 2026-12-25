/**
 * Para onde vai o que sobrou no mês (ideia B10): uma ordem comum, em reais e em centavos
 * exatos. Primeiro a reserva até a meta, depois a dívida cara de juros mais altos, os
 * objetivos com prazo e, por fim, investir. É uma sugestão de ordem, não uma recomendação.
 */
import type { Loan, Objective } from "./api";
import { fromCents, percentOfMoney, subtractMoney, toCents } from "./decimal";
import { toChartNumber } from "./format";
import { averageExpense } from "./insights";
import { ratePct } from "./loans";
import { objectiveView } from "./objectives";
import type { FinanceMonthFlow } from "./finance";

/** Dívida com juros abaixo disso não passa na frente dos objetivos (referência de bolso). */
export const EXPENSIVE_PCT = 15;
/** Sem meta de reserva cadastrada, o alvo é este tanto de meses do gasto médio. */
export const RESERVE_MONTHS = 6;

export type LeftoverStep = {
  key: string;
  label: string;
  amount: string;
  why: string;
  href: string;
};

type ReserveState = {
  current_value: string;
  locked_value: string;
  goal: { target: string } | null;
};

const ZERO = BigInt(0);

/** O que falta na reserva; `null` sem meta e sem gasto médio para estimar uma. */
function reserveGap(reserve: ReserveState | null, average: string | null): string | null {
  const target =
    reserve?.goal?.target ??
    (average === null ? null : percentOfMoney(average, RESERVE_MONTHS * 10000));
  if (target === null) return null;
  const liquid = reserve ? subtractMoney(reserve.current_value, reserve.locked_value) : "0.00";
  return subtractMoney(target, liquid);
}

export function leftoverPlan(input: {
  leftover: string;
  reserve: ReserveState | null;
  /** Meses fechados em reais, para o gasto médio. */
  closed: FinanceMonthFlow[];
  loans: Pick<Loan, "id" | "name" | "balance" | "yearly_pct" | "next_payment">[];
  objectives: Objective[];
  accounts: { id: string; name: string; balance: string }[];
  today: string;
}): LeftoverStep[] {
  let left = toCents(input.leftover);
  const steps: LeftoverStep[] = [];
  const give = (need: string, step: Omit<LeftoverStep, "amount">) => {
    const wanted = toCents(need);
    const part = wanted < left ? wanted : left;
    if (part <= ZERO) return;
    left -= part;
    steps.push({ ...step, amount: fromCents(part) });
  };

  const gap = reserveGap(input.reserve, averageExpense(input.closed));
  if (gap !== null) {
    give(gap, {
      key: "reserve",
      label: "Reserva de emergência",
      why: input.reserve?.goal
        ? "para chegar à sua meta de reserva"
        : `para chegar a ${RESERVE_MONTHS} meses dos seus gastos`,
      href: "/reserva",
    });
  }
  const expensive = input.loans
    .filter((l) => l.next_payment !== null && toChartNumber(l.yearly_pct) >= EXPENSIVE_PCT)
    .sort((a, b) => toChartNumber(b.yearly_pct) - toChartNumber(a.yearly_pct));
  for (const loan of expensive) {
    give(loan.balance, {
      key: `loan-${loan.id}`,
      label: `Adiantar ${loan.name}`,
      why: `cobra ${ratePct(loan.yearly_pct)}% ao ano`,
      href: "/financas?aba=dividas",
    });
  }
  const dated = input.objectives
    .filter((o) => o.target_month !== null)
    .sort((a, b) => (a.target_month ?? "").localeCompare(b.target_month ?? ""));
  for (const objective of dated) {
    const view = objectiveView(objective, input.accounts, input.today);
    if (view.unknown || view.reached) continue;
    // Com prazo pela frente, a parte do mês; no mês-alvo ou atrasado, tudo o que falta.
    give(view.perMonth ?? view.missing, {
      key: `objective-${objective.id}`,
      label: objective.name,
      why: view.perMonth === null ? "o prazo chegou" : "a parte deste mês para chegar no prazo",
      href: "/objetivos",
    });
  }
  give(fromCents(left), {
    key: "invest",
    label: "Investir",
    why: "o que resta, seguindo as metas da sua carteira",
    href: "/carteira",
  });
  return steps;
}

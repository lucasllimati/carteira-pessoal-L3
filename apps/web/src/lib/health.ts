/**
 * Nota da saúde financeira (ideia C3): de 0 a 100, com os critérios à vista. Cada critério
 * ganha pontos em linha reta entre o pior e o alvo; o que não dá para medir fica fora, e a
 * nota é sobre o que foi medido. São referências de bolso, não regra.
 */
import type { AssetClass, FinanceSummary, Loan } from "./api";
import { percentOf, sumMoney } from "./decimal";
import { toChartNumber } from "./format";
import {
  averageIncome,
  closedMonths,
  formatRate,
  incomeCoverage,
  liquidReserve,
  monthsLabel,
  realSpending,
  reserveMonths,
  savingsRate,
} from "./insights";

export type CriterionKey = "reserve" | "savings" | "debt" | "concentration" | "income";

type Rule = {
  label: string;
  weight: number;
  /** Onde os pontos são zero e onde são todos. */
  worst: number;
  best: number;
  target: string;
  /** O que fazer quando é este o critério que mais aumenta a nota. */
  step: string;
  /** O que falta para medir. */
  missing: string;
  href: string;
};

export const RULES: Record<CriterionKey, Rule> = {
  reserve: {
    label: "Reserva de emergência",
    weight: 30,
    worst: 0,
    best: 6,
    target: "6 meses de gastos",
    step: "Aproximar a reserva de 6 meses de gastos.",
    missing: "gastos em Finanças",
    href: "/reserva",
  },
  savings: {
    label: "Quanto sobra do que entra",
    weight: 25,
    worst: 0,
    best: 20,
    target: "20%",
    step: "Fazer sobrar 20% do que entra.",
    missing: "receitas em Finanças",
    href: "/financas",
  },
  debt: {
    label: "Parcelas de dívidas na renda",
    weight: 20,
    worst: 30,
    best: 0,
    target: "0%",
    step: "Diminuir as parcelas, começando pela dívida de juros mais altos.",
    missing: "receitas em Finanças",
    href: "/financas?aba=dividas",
  },
  income: {
    label: "Gastos pagos pelos proventos",
    weight: 15,
    worst: 0,
    best: 100,
    target: "100%",
    step: "Aumentar os proventos aos poucos: é o critério mais lento.",
    missing: "proventos recebidos",
    href: "/proventos",
  },
  concentration: {
    label: "Peso do maior ativo",
    weight: 10,
    worst: 50,
    best: 20,
    target: "até 20%",
    step: "Diluir o maior ativo com os próximos aportes.",
    missing: "investimentos",
    href: "/analise",
  },
};

const ORDER: CriterionKey[] = ["reserve", "savings", "debt", "income", "concentration"];
/** Com menos que isso, um número só diria pouco. */
export const MIN_MEASURED = 3;
/** Já são muitos ativos num só: não contam como concentração. O Tesouro também não. */
const DIVERSIFIED: AssetClass[] = ["etfs", "etfs_exterior", "fundos", "tesouro"];

export type Measured = { key: CriterionKey; value: string; points: number };

/** `null` em `reserve` ou `loans` = não carregou; reserva não cadastrada é zero. */
export type HealthInput = {
  finance: Pick<FinanceSummary, "month" | "closed"> | null;
  reserve: { current_value: string; locked_value: string } | null;
  loans: Pick<Loan, "next_payment">[] | null;
  monthlyIncome: string | null;
  positions: { weight_pct: string; asset_class: AssetClass }[];
};

function pointsOf(key: CriterionKey, value: number): number {
  const { weight, worst, best } = RULES[key];
  const reached = (value - worst) / (best - worst);
  return Math.round(Math.min(1, Math.max(0, reached)) * weight);
}

function values(input: HealthInput): Record<CriterionKey, string | null> {
  const flows = input.finance ? closedMonths(input.finance.closed, "BRL", input.finance.month) : [];
  const spending = realSpending(input.finance);
  const earned = averageIncome(flows);
  const payments = input.loans
    ? sumMoney(input.loans.map((loan) => loan.next_payment ?? "0.00"))
    : null;
  const single = input.positions.filter((p) => !DIVERSIFIED.includes(p.asset_class));
  return {
    reserve: input.reserve ? reserveMonths(liquidReserve(input.reserve), spending) : null,
    savings: savingsRate(flows),
    debt: payments === null || earned === null ? null : percentOf(payments, earned),
    income: input.monthlyIncome === null ? null : incomeCoverage(input.monthlyIncome, spending),
    concentration:
      input.positions.length === 0
        ? null
        : String(Math.max(0, ...single.map((p) => toChartNumber(p.weight_pct)))),
  };
}

export function healthScore(input: HealthInput) {
  const found = values(input);
  const measured: Measured[] = [];
  const missing: CriterionKey[] = [];
  for (const key of ORDER) {
    const value = found[key];
    if (value === null) missing.push(key);
    else measured.push({ key, value, points: pointsOf(key, toChartNumber(value)) });
  }
  const possible = measured.reduce((sum, item) => sum + RULES[item.key].weight, 0);
  const earned = measured.reduce((sum, item) => sum + item.points, 0);
  const lost = (item: Measured) => RULES[item.key].weight - item.points;
  const next = [...measured].sort((a, b) => lost(b) - lost(a))[0];
  return {
    score: measured.length < MIN_MEASURED ? null : Math.round((earned / possible) * 100),
    measured,
    missing,
    /** O critério que mais aumenta a nota; `null` se todos estão no máximo. */
    next: next && lost(next) > 0 ? next.key : null,
  };
}

/** "3,5 meses", "12,0%". */
export function criterionValue({ key, value }: Measured): string {
  return key === "reserve" ? monthsLabel(value) : formatRate(value, false);
}

export function scoreLabel(score: number): string {
  if (score >= 80) return "Muito boa";
  if (score >= 60) return "Boa";
  return score >= 40 ? "No caminho" : "Pede atenção";
}

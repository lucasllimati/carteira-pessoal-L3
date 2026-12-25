/**
 * Visão consolidada (plano 2026-11-30, fase 1): patrimônio líquido, taxa de poupança,
 * reserva medida em meses de gasto e quanto dos gastos os proventos cobrem. Sem conta
 * com `number`: tudo em centavos (`decimal.ts`), a partir das respostas que já existem.
 */
import { convertMoney, divideMoney, percentOf, ratio, subtractMoney, sumMoney } from "./decimal";
import type { FinanceMonthFlow } from "./finance";
import type { CurrencyCode } from "./format";

const ZERO = /^-?0(\.0+)?$/;

function isZero(value: string): boolean {
  return ZERO.test(value);
}

/** Os meses já fechados (antes de `current`) de uma moeda: o mês em curso puxaria a média. */
export function closedMonths(
  trend: FinanceMonthFlow[],
  currency: CurrencyCode,
  current: string,
): FinanceMonthFlow[] {
  return trend.filter((f) => f.currency === currency && f.month < current);
}

/** (receitas − gastos) ÷ receitas, em %, somando os meses; `null` sem receita. */
export function savingsRate(flows: FinanceMonthFlow[]): string | null {
  const income = sumMoney(flows.map((f) => f.income));
  if (isZero(income) || income.startsWith("-")) return null;
  return percentOf(subtractMoney(income, sumMoney(flows.map((f) => f.expense))), income);
}

function withMovement(flows: FinanceMonthFlow[]): FinanceMonthFlow[] {
  return flows.filter((f) => !isZero(f.income) || !isZero(f.expense));
}

/** Quantos meses tiveram algum movimento (os que entram nas médias). */
export function activeMonths(flows: FinanceMonthFlow[]): number {
  return withMovement(flows).length;
}

/** Gasto médio dos meses com movimento; `null` se nada saiu. */
export function averageExpense(flows: FinanceMonthFlow[]): string | null {
  const active = withMovement(flows);
  const total = sumMoney(active.map((f) => f.expense));
  if (active.length === 0 || isZero(total) || total.startsWith("-")) return null;
  return divideMoney(total, active.length);
}

/** Receita média dos meses com movimento; `null` se nada entrou. */
export function averageIncome(flows: FinanceMonthFlow[]): string | null {
  const active = withMovement(flows);
  const total = sumMoney(active.map((f) => f.income));
  if (active.length === 0 || isZero(total) || total.startsWith("-")) return null;
  return divideMoney(total, active.length);
}

/**
 * O gasto médio real, a base única da reserva em meses em toda tela (item 15): os 12
 * meses fechados antes do mês do resumo (`closed`), em reais, só os com movimento. A
 * série já vem sem "Para terceiros (a receber)" (decisão D1). `null` sem resumo ou gasto.
 */
export function realSpending(
  summary: { month: string; closed: FinanceMonthFlow[] } | null,
): string | null {
  return summary ? averageExpense(closedMonths(summary.closed, "BRL", summary.month)) : null;
}

/** A parte da reserva que dá para sacar já: sem o que só vence depois de hoje. */
export function liquidReserve(overview: { current_value: string; locked_value: string }): string {
  return subtractMoney(overview.current_value, overview.locked_value);
}

/** Quantos meses de gasto real a reserva cobre (uma casa). */
export function reserveMonths(reserve: string, average: string | null): string | null {
  return average === null ? null : ratio(reserve, average, 1);
}

/** Média mensal dos proventos ÷ gasto médio, em %. */
export function incomeCoverage(monthlyIncome: string, average: string | null): string | null {
  return average === null ? null : percentOf(monthlyIncome, average);
}

export type NetWorthPart = {
  key: "investments" | "reserve" | "cash" | "cards";
  label: string;
  amount: string;
};

/**
 * Investimentos + reserva + contas + cartões (saldo com sinal). `parts` são os bens
 * (positivos, para a barra); `debts` o que se deve, em valor positivo: faturas e conta no
 * negativo. Partes zeradas ficam fora.
 */
export function netWorth(input: {
  investments: string;
  reserve: string;
  cash: string;
  cards: string;
}): { total: string; parts: NetWorthPart[]; debts: NetWorthPart[] } {
  const all: NetWorthPart[] = [
    { key: "investments", label: "Investimentos", amount: input.investments },
    { key: "reserve", label: "Reserva", amount: input.reserve },
    {
      key: "cash",
      label: input.cash.startsWith("-") ? "Contas no negativo" : "Contas",
      amount: input.cash,
    },
    {
      key: "cards",
      label: input.cards.startsWith("-") ? "Faturas de cartão" : "Crédito nos cartões",
      amount: input.cards,
    },
  ];
  const live = all.filter((p) => !isZero(p.amount));
  return {
    total: sumMoney(all.map((p) => p.amount)),
    parts: live.filter((p) => !p.amount.startsWith("-")),
    debts: live
      .filter((p) => p.amount.startsWith("-"))
      .map((p) => ({ ...p, amount: p.amount.slice(1) })),
  };
}

const MONTHS_COUNT = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

/** "4.2" → "4,2" (meses de reserva; `number` só para formatar a razão, não dinheiro). */
export function formatMonthsCount(months: string): string {
  return MONTHS_COUNT.format(Number(months));
}

const RATE = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** Percentual de uma casa ("25.9" → "25,9%"), como sai de `percentOf`. */
export function formatRate(value: string, hidden: boolean): string {
  return hidden ? "•••••" : `${RATE.format(Number(value))}%`;
}

/** "1.0" → "1 mês", "4.2" → "4,2 meses" (menos de dois é singular). */
export function monthsLabel(months: string): string {
  const value = Number(months);
  return `${formatMonthsCount(months)} ${Math.abs(value) < 2 ? "mês" : "meses"}`;
}

export type GainStep = { key: "unrealized" | "realized" | "income"; label: string; amount: string };

/**
 * De onde veio o ganho (plano 2026-11-30, fase 5): resultado das posições abertas
 * (mercado − custo; sem cotações fica fora e é avisado), lucro nas vendas e
 * proventos recebidos, somados em centavos.
 */
export function gainSteps(summary: {
  unrealized_profit: string | null;
  realized_profit: string;
  income_received: string;
  /** Posições sem cotação: ficam fora do resultado das posições (o ganho sai menor e é avisado). */
  positions_without_quote?: number;
}): { steps: GainStep[]; total: string; withoutQuotes: boolean; missingQuotes: number } {
  const steps: GainStep[] = [
    ...(summary.unrealized_profit === null
      ? []
      : [
          {
            key: "unrealized" as const,
            label: "Resultado das posições",
            amount: summary.unrealized_profit,
          },
        ]),
    { key: "realized", label: "Lucro nas vendas", amount: summary.realized_profit },
    { key: "income", label: "Proventos recebidos", amount: summary.income_received },
  ];
  return {
    steps,
    total: sumMoney(steps.map((s) => s.amount)),
    withoutQuotes: summary.unrealized_profit === null,
    missingQuotes: summary.unrealized_profit === null ? 0 : (summary.positions_without_quote ?? 0),
  };
}

export type WaterfallBar = { low: number; high: number };

/**
 * Degraus da cascata (só para desenhar): cada passo vai do total acumulado antes ao de
 * depois; o último, do zero ao total. `top`/`bottom` incluem o zero, e a escala nunca é
 * vazia.
 */
export function waterfallBars(amounts: string[]): {
  bars: WaterfallBar[];
  top: number;
  bottom: number;
} {
  const ends = amounts.reduce<number[]>(
    (all, amount) => [...all, (all[all.length - 1] ?? 0) + Number(amount)],
    [],
  );
  const bars = ends.map((to, i) => {
    const from = i === 0 ? 0 : ends[i - 1];
    return { low: Math.min(from, to), high: Math.max(from, to) };
  });
  const total = ends[ends.length - 1] ?? 0;
  bars.push({ low: Math.min(0, total), high: Math.max(0, total) });
  const top = Math.max(0, ...ends);
  const bottom = Math.min(0, ...ends);
  return { bars, top: top === bottom ? top + 1 : top, bottom };
}

export type NetWorthAmounts = Parameters<typeof netWorth>[0];

/** Há algum valor em outra moeda a converter. */
export function hasAmounts(amounts: NetWorthAmounts): boolean {
  return Object.values(amounts).some((value) => !isZero(value));
}

/** Soma às partes em reais as partes em dólar convertidas pela cotação, parte a parte. */
export function addConverted(
  brl: NetWorthAmounts,
  usd: NetWorthAmounts,
  rate: string,
): NetWorthAmounts {
  const part = (key: keyof NetWorthAmounts) => sumMoney([brl[key], convertMoney(usd[key], rate)]);
  return {
    investments: part("investments"),
    reserve: part("reserve"),
    cash: part("cash"),
    cards: part("cards"),
  };
}

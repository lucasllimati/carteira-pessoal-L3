/**
 * "Você há um ano": patrimônio, proventos por mês e taxa de poupança de hoje ao lado dos de um
 * ano atrás. Proventos e poupança comparam 12 meses fechados com os 12 anteriores.
 */
import type { NetWorthPoint } from "./api";
import { divideMoney, percentOf, subtractMoney, sumMoney, toCents } from "./decimal";
import { type FinanceMonthFlow, shiftMonth } from "./finance";
import type { CurrencyCode } from "./format";
import { savingsRate } from "./insights";

export type YearAgoRow = {
  key: "net_worth" | "income" | "savings";
  kind: "money" | "percent";
  then: string;
  now: string;
  /** Dinheiro: a diferença. Poupança: pontos percentuais. */
  change: string;
  /** Só em dinheiro, e só com um ponto de partida positivo. */
  changePct: string | null;
};

const ZERO = BigInt(0);

function moneyRow(key: YearAgoRow["key"], then: string, now: string): YearAgoRow {
  const change = subtractMoney(now, then);
  return {
    key,
    kind: "money",
    then,
    now,
    change,
    changePct: toCents(then) > ZERO ? percentOf(change, then) : null,
  };
}

/** Média mensal dos 12 meses antes de `month`; `null` se nada caiu neles. */
function monthlyIncome(
  months: { month: string; currency: CurrencyCode; amount: string }[],
  month: string,
): string | null {
  const first = shiftMonth(month, -12);
  const mine = months.filter((m) => m.currency === "BRL" && m.month >= first && m.month < month);
  return mine.length === 0 ? null : divideMoney(sumMoney(mine.map((m) => m.amount)), 12);
}

const rateOf = (flows: FinanceMonthFlow[]) =>
  savingsRate(flows.filter((flow) => flow.currency === "BRL"));

/** Só as linhas com dado nas duas pontas. */
export function yearAgo(input: {
  month: string;
  history: NetWorthPoint[];
  income: { month: string; currency: CurrencyCode; amount: string }[];
  closed: FinanceMonthFlow[];
  closedBefore: FinanceMonthFlow[];
}): YearAgoRow[] {
  const past = shiftMonth(input.month, -12);
  const total = (month: string) => input.history.find((p) => p.month === month)?.total ?? null;
  const rows: YearAgoRow[] = [];
  const [worthThen, worthNow] = [total(past), total(input.month)];
  // Zero nos dois ou no começo: a pessoa ainda não registrava nada, e não há o que comparar.
  if (worthThen !== null && worthNow !== null && toCents(worthThen) !== ZERO) {
    rows.push(moneyRow("net_worth", worthThen, worthNow));
  }
  const [incomeThen, incomeNow] = [
    monthlyIncome(input.income, past),
    monthlyIncome(input.income, input.month),
  ];
  if (incomeThen !== null && incomeNow !== null) {
    rows.push(moneyRow("income", incomeThen, incomeNow));
  }
  const [rateThen, rateNow] = [rateOf(input.closedBefore), rateOf(input.closed)];
  if (rateThen !== null && rateNow !== null) {
    rows.push({
      key: "savings",
      kind: "percent",
      then: rateThen,
      now: rateNow,
      change: (Number(rateNow) - Number(rateThen)).toFixed(1),
      changePct: null,
    });
  }
  return rows;
}

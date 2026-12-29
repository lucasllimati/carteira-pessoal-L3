/**
 * Dinheiro por prazo e teste de aperto: quanto dá para usar hoje, em poucos dias ou só no
 * vencimento, e por quantos meses isso paga as contas. Tudo em centavos; é uma simulação.
 */
import type { Holding } from "./api";
import { percentOfMoney, ratio, subtractMoney, sumMoney, toCents } from "./decimal";

type Held = Pick<
  Holding,
  | "name"
  | "asset_class"
  | "currency"
  | "current_value"
  | "closed"
  | "is_emergency_reserve"
  | "maturity_date"
  | "is_box"
>;

export type LiquidityInput = {
  /** Saldo das contas em reais; negativo = cheque especial. */
  cash: string;
  /** Faturas de cartão, negativas quando há dívida. */
  cards: string;
  reserve: { current_value: string; locked_value: string } | null;
  holdings: readonly Held[];
  /** Ações, FIIs e ETFs em reais, e o que está em dólar já convertido. */
  stocks: string;
  abroad: string;
  today: string;
};

export type Locked = { name: string; amount: string; until: string | null };
export type Liquidity = {
  /** Contas, a parte da reserva que não vence depois e as caixinhas. */
  now: string;
  /** Bolsa, exterior, Tesouro e cripto: vende e recebe em dias. */
  stocks: string;
  otherDays: string;
  /** Sem data de vencimento informada: depende do que foi combinado. */
  unknown: string;
  locked: string;
  /** O que trava, do que vence antes para o que vence depois. */
  list: Locked[];
  debts: string;
  /** O que dá para usar em poucos dias, menos as faturas. */
  available: string;
  total: string;
};

const DAYS = new Set(["tesouro", "cripto"]);
const positive = (value: string) => (value.startsWith("-") ? "0.00" : value);

export function liquidityOf(input: LiquidityInput): Liquidity {
  const now = [input.cash];
  const days: string[] = [];
  const unknown: string[] = [];
  const list: Locked[] = [];
  if (input.reserve) {
    now.push(subtractMoney(input.reserve.current_value, input.reserve.locked_value));
    if (toCents(input.reserve.locked_value) > BigInt(0))
      list.push({ name: "Parte da reserva", amount: input.reserve.locked_value, until: null });
  }
  for (const item of input.holdings) {
    if (item.closed || item.is_emergency_reserve || item.currency !== "BRL") continue;
    const amount = item.current_value;
    if (toCents(amount) <= BigInt(0)) continue;
    if (item.is_box || item.asset_class === "caixa") now.push(amount);
    else if (DAYS.has(item.asset_class)) days.push(amount);
    else if (item.maturity_date === null) unknown.push(amount);
    // Já venceu: o dinheiro está para cair.
    else if (item.maturity_date <= input.today) days.push(amount);
    else list.push({ name: item.name, amount, until: item.maturity_date });
  }
  list.sort((a, b) => (a.until ?? "9999").localeCompare(b.until ?? "9999"));
  const stocks = sumMoney([input.stocks, input.abroad]);
  const ready = sumMoney(now);
  const otherDays = sumMoney(days);
  const locked = sumMoney(list.map((item) => item.amount));
  const debts = input.cards.startsWith("-") ? input.cards.slice(1) : "0.00";
  const loose = sumMoney(unknown);
  return {
    now: ready,
    stocks,
    otherDays,
    unknown: loose,
    locked,
    list,
    debts,
    available: subtractMoney(sumMoney([ready, stocks, otherDays]), debts),
    total: subtractMoney(sumMoney([ready, stocks, otherDays, loose, locked]), debts),
  };
}

export type Squeeze = {
  /** Centésimos de %: 3000 = renda 30% menor. */
  incomeCut: number;
  expenseUp: number;
  marketDrop: number;
  months: number;
};

export const SQUEEZES: { label: string; value: Squeeze }[] = [
  {
    label: "Renda 30% menor",
    value: { incomeCut: 3000, expenseUp: 0, marketDrop: 0, months: 6 },
  },
  { label: "Sem renda", value: { incomeCut: 10000, expenseUp: 0, marketDrop: 0, months: 6 } },
  {
    label: "Preços sobem",
    value: { incomeCut: 0, expenseUp: 1000, marketDrop: 0, months: 12 },
  },
  {
    label: "Tudo junto",
    value: { incomeCut: 3000, expenseUp: 1000, marketDrop: 3500, months: 6 },
  },
];

export type SqueezeResult = {
  income: string;
  expense: string;
  /** O que falta por mês; zero ou negativo = ainda sobra. */
  gap: string;
  /** Tudo o que falta no período. */
  needed: string;
  /** De onde sai, nesta ordem; `missing` é o que ninguém cobre. */
  fromNow: string;
  fromDays: string;
  missing: string;
  /** Meses que o dinheiro disponível aguenta; `null` = sobra todo mês. */
  runway: string | null;
  verdict: "surplus" | "now" | "days" | "short";
};

const least = (a: string, b: string) => (toCents(a) < toCents(b) ? a : b);
const times = (value: string, count: number) => percentOfMoney(value, count * 10000);

export function squeeze(
  flow: { income: string; expense: string },
  money: Pick<Liquidity, "now" | "stocks" | "otherDays" | "debts">,
  test: Squeeze,
): SqueezeResult {
  const income = percentOfMoney(flow.income, 10000 - test.incomeCut);
  const expense = percentOfMoney(flow.expense, 10000 + test.expenseUp);
  const gap = subtractMoney(expense, income);
  const now = positive(subtractMoney(money.now, money.debts));
  // A fatura (e a conta no negativo) que passa do que há sai do que se vende.
  const owed = positive(subtractMoney(money.debts, money.now));
  const sold = sumMoney([percentOfMoney(money.stocks, 10000 - test.marketDrop), money.otherDays]);
  const days = positive(subtractMoney(sold, owed));
  if (toCents(gap) <= BigInt(0))
    return {
      income,
      expense,
      gap,
      needed: "0.00",
      fromNow: "0.00",
      fromDays: "0.00",
      missing: "0.00",
      runway: null,
      verdict: "surplus",
    };
  const needed = times(gap, test.months);
  const fromNow = least(needed, now);
  const fromDays = least(subtractMoney(needed, fromNow), days);
  const missing = subtractMoney(needed, sumMoney([fromNow, fromDays]));
  return {
    income,
    expense,
    gap,
    needed,
    fromNow,
    fromDays,
    missing,
    runway: ratio(sumMoney([now, days]), gap, 1),
    verdict:
      toCents(missing) > BigInt(0) ? "short" : toCents(fromDays) > BigInt(0) ? "days" : "now",
  };
}

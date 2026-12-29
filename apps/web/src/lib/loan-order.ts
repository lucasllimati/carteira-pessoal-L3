/**
 * Qual dívida pagar primeiro: a mesma sobra por mês indo para a de juros mais altos ou para a
 * menor, e o que muda no prazo e nos juros. Simulação mês a mês em centavos inteiros, a partir
 * do saldo de hoje; seguro e tarifa do contrato ficam fora.
 */
import type { Loan } from "./api";
import { fromCents, toCents } from "./decimal";
import { toChartNumber } from "./format";

export type OrderKey = "none" | "rate" | "size";
export type OrderResult = {
  key: OrderKey;
  months: number;
  interest: string;
  /** Na ordem em que terminam. */
  finished: { name: string; month: number }[];
};

type Debt = { name: string; left: number; rate: number; fixed: number; amortization: number };

/** Um financiamento de 35 anos cabe com folga; passou disso, a parcela não vence os juros. */
const MAX_MONTHS = 600;

const monthlyRate = (loan: Loan) => {
  const pct = toChartNumber(loan.rate_pct) / 100;
  return loan.rate_period === "month" ? pct : (1 + pct) ** (1 / 12) - 1;
};

function debtOf(loan: Loan): Debt {
  const left = Number(toCents(loan.balance));
  const payment = Number(toCents(loan.next_payment ?? "0.00"));
  const rate = monthlyRate(loan);
  return {
    name: loan.name,
    left,
    rate,
    fixed: loan.method === "price" ? payment : 0,
    // SAC: a mesma parte da dívida todo mês, mais os juros do que falta.
    amortization: loan.method === "sac" ? Math.max(payment - Math.round(left * rate), 1) : 0,
  };
}

export const openLoans = (loans: Loan[]) => loans.filter((loan) => loan.next_payment !== null);

/** `null` quando alguma dívida nunca terminaria. */
export function payInOrder(loans: Loan[], extra: string, key: OrderKey): OrderResult | null {
  const debts = openLoans(loans).map(debtOf);
  const spare = key === "none" ? 0 : Number(toCents(extra));
  const first = (a: Debt, b: Debt) =>
    key === "size" ? a.left - b.left || b.rate - a.rate : b.rate - a.rate || a.left - b.left;
  let interest = 0;
  let month = 0;
  const finished: OrderResult["finished"] = [];
  // A parcela de quem terminou continua sendo paga, agora na próxima da fila.
  let freed = 0;
  while (debts.some((d) => d.left > 0)) {
    month += 1;
    if (month > MAX_MONTHS) return null;
    let pool = spare + (key === "none" ? 0 : freed);
    for (const debt of debts) {
      if (debt.left <= 0) continue;
      const cost = Math.round(debt.left * debt.rate);
      interest += cost;
      const due = debt.fixed || debt.amortization + cost;
      const paid = Math.min(debt.left + cost, due);
      debt.left += cost - paid;
      if (debt.left <= 0) {
        pool += key === "none" ? 0 : due - paid;
        freed += due;
        finished.push({ name: debt.name, month });
      }
    }
    for (const debt of debts.filter((d) => d.left > 0).sort(first)) {
      const paid = Math.min(debt.left, pool);
      debt.left -= paid;
      pool -= paid;
      if (debt.left <= 0) {
        freed += debt.fixed || debt.amortization;
        finished.push({ name: debt.name, month });
      }
      if (pool <= 0) break;
    }
  }
  return { key, months: month, interest: fromCents(BigInt(interest)), finished };
}

export type OrderComparison = { none: OrderResult; rate: OrderResult; size: OrderResult };

export function compareOrders(loans: Loan[], extra: string): OrderComparison | null {
  const [none, rate, size] = (["none", "rate", "size"] as const).map((key) =>
    payInOrder(loans, extra, key),
  );
  return none && rate && size ? { none, rate, size } : null;
}

/** Quem recebe a sobra primeiro em cada ordem. */
export function firstInLine(loans: Loan[], key: "rate" | "size"): Loan | null {
  const sorted = [...openLoans(loans)].sort((a, b) => {
    const [rate, size] = [
      monthlyRate(b) - monthlyRate(a),
      Number(toCents(a.balance) - toCents(b.balance)),
    ];
    return key === "rate" ? rate || size : size || rate;
  });
  return sorted[0] ?? null;
}

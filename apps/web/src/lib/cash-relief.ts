/** Quando as parcelas acabam: o que cartão e dívidas já tomam por mês, e quando isso alivia. */
import type { Installment } from "./api";
import { subtractMoney, sumMoney, toCents } from "./decimal";
import { shiftMonth } from "./finance";

export type ReliefMonth = {
  month: string;
  card: string;
  principal: string;
  interest: string;
  total: string;
};
/** A partir de `month`, `amount` por mês fica livre. */
export type Relief = { month: string; name: string; amount: string };

export function cashRelief(
  months: readonly { month: string; installments: string }[],
  loans: readonly { name: string; installments: readonly Installment[] }[],
): { months: ReliefMonth[]; reliefs: Relief[] } {
  const rows = months.map(({ month, installments }) => {
    const due = loans.flatMap((loan) =>
      loan.installments.filter((item) => item.due.startsWith(month)),
    );
    const principal = sumMoney(due.map((item) => item.principal));
    const interest = sumMoney(due.map((item) => item.interest));
    return {
      month,
      card: installments,
      principal,
      interest,
      total: sumMoney([installments, principal, interest]),
    };
  });
  const last = months.at(-1)?.month ?? "";
  const cards = months.slice(1).flatMap(({ month, installments }, index) => {
    const drop = subtractMoney(months[index].installments, installments);
    return toCents(drop) > BigInt(0) ? [{ month, name: "Parcelas do cartão", amount: drop }] : [];
  });
  const debts = loans.flatMap((loan) => {
    const end = loan.installments.at(-1);
    if (!end) return [];
    const free = shiftMonth(end.due.slice(0, 7), 1);
    return free > (months[0]?.month ?? "") && free <= last
      ? [{ month: free, name: loan.name, amount: end.payment }]
      : [];
  });
  return {
    months: rows,
    reliefs: [...cards, ...debts].sort((a, b) => a.month.localeCompare(b.month)),
  };
}

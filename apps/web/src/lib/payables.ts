/** O que a pessoa deve: como pagar, quando, desde quando e o saldo com cada um. */
import type { Payable, PayableInput, PayMethod, Receivable } from "./api";
import { sumMoney, subtractMoney, toCents } from "./decimal";
import { byPerson } from "./receivables";

export const METHODS: { value: PayMethod; label: string }[] = [
  { value: "pix", label: "Pix" },
  { value: "cash", label: "Dinheiro" },
  { value: "card", label: "Cartão" },
  { value: "transfer", label: "Transferência" },
  { value: "other", label: "Outro jeito" },
];
export const methodLabel = (method: PayMethod | null) =>
  METHODS.find((m) => m.value === method)?.label ?? null;

/** A dívida como está, com uma mudança só. */
export const payableInput = (item: Payable, change: Partial<PayableInput>): PayableInput => ({
  who: item.who,
  note: item.note,
  amount: item.amount,
  bought_on: item.bought_on,
  remind_on: item.remind_on,
  method: item.method,
  ...change,
});

export const samePerson = (a: string, b: string) =>
  a.trim().toLocaleLowerCase("pt-BR") === b.trim().toLocaleLowerCase("pt-BR");

export type Balance = {
  /** Em reais. */
  receive: string;
  pay: string;
  net: string;
  /** Quem deve e também é credor: o que sobra de um lado depois de descontar. */
  both: { who: string; receive: string; pay: string; net: string }[];
};

export function balanceOf(
  receivables: readonly Receivable[],
  payables: readonly Payable[],
): Balance {
  const owed = receivables.filter((r) => r.currency === "BRL");
  const receive = sumMoney(owed.map((r) => r.amount));
  const pay = sumMoney(payables.map((p) => p.amount));
  const debts = byPerson(payables.map((p) => ({ ...p, currency: "BRL" as const })));
  return {
    receive,
    pay,
    net: subtractMoney(receive, pay),
    both: byPerson(owed.filter((r) => r.who !== null)).flatMap(({ who, brl }) => {
      const debt = debts.find((d) => samePerson(d.who, who));
      return debt ? [{ who, receive: brl, pay: debt.brl, net: subtractMoney(brl, debt.brl) }] : [];
    }),
  };
}

/** Um pagamento para várias dívidas: as que ele alcança, na ordem da lista. */
export function coveredBy(items: readonly Payable[], amount: string): Payable[] {
  let rest = toCents(amount.replace("-", ""));
  return items.filter((item) => {
    if (rest <= BigInt(0)) return false;
    rest -= toCents(item.amount);
    return true;
  });
}

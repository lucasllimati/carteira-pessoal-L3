/** Cashback, pontos e milhas (ideia B7): textos do saldo, da validade e do ano do cartão. */
import type { Reward } from "./api";
import { subtractMoney } from "./decimal";
import { formatMoney, formatQuantity } from "./format";
import { count } from "./plural";

export const KIND_LABEL: Record<Reward["kind"], string> = {
  points: "Pontos",
  miles: "Milhas",
  cashback: "Cashback",
};

/** "12.000 pontos", "3.000 milhas" ou "R$ 10,55". */
export function rewardAmount(kind: Reward["kind"], value: string, hidden: boolean): string {
  if (kind === "cashback") return formatMoney(value, "BRL", hidden);
  return `${formatQuantity(value, hidden)} ${kind === "miles" ? "milhas" : "pontos"}`;
}

const SOON_DAYS = 60;
const dayNumber = (iso: string) => Date.parse(`${iso}T00:00:00Z`) / 86_400_000;

/** Quando vence, em palavras; `urgent` até 60 dias antes, e `past` depois do dia. */
export function expiry(expiresOn: string, today: string) {
  const days = dayNumber(expiresOn) - dayNumber(today);
  const text =
    days < 0
      ? "já venceu"
      : days === 0
        ? "vence hoje"
        : days === 1
          ? "vence amanhã"
          : `vence em ${count(days, "dia", "dias")}`;
  return { text, urgent: days >= 0 && days <= SOON_DAYS, past: days < 0 };
}

/** O que o cartão devolveu menos a anuidade do ano; `null` se a pessoa não informou. */
export function yearResult(reward: Pick<Reward, "result_year" | "returned" | "fee">) {
  if (reward.result_year === null || reward.returned === null || reward.fee === null) return null;
  return { year: reward.result_year, net: subtractMoney(reward.returned, reward.fee) };
}

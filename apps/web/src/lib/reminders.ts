/** Lembretes sem valor nem dia certo: garantia perto de acabar e motivo de compra para reler. */
import type { PurchaseReason, Warranty } from "./api";
import { ACTION_VERB } from "./decisions";
import { daysBetween } from "./day-count";
import { formatDate } from "./format";
import { count } from "./plural";

/** O mesmo prazo do aviso no celular. */
const WARRANTY_DAYS = 30;

/** Quando acaba, em palavras; `soon` nos últimos 30 dias, `past` depois do dia. */
export function warrantyEnd(endsOn: string, today: string) {
  const days = daysBetween(today, endsOn);
  const text =
    days < 0
      ? `acabou em ${formatDate(endsOn)}`
      : days === 0
        ? "acaba hoje"
        : days === 1
          ? "acaba amanhã"
          : days <= WARRANTY_DAYS
            ? `acaba em ${count(days, "dia", "dias")}`
            : `vale até ${formatDate(endsOn)}`;
  return { text, soon: days >= 0 && days <= WARRANTY_DAYS, past: days < 0 };
}

export type Reminder = { id: string; text: string; href: string };

export function reminders(
  reasons: readonly PurchaseReason[],
  warranties: readonly Warranty[],
  today: string,
): Reminder[] {
  return [
    ...warranties.flatMap((item) => {
      const end = warrantyEnd(item.ends_on, today);
      return end.soon
        ? {
            id: item.id,
            text: `A garantia de ${item.name} ${end.text}`,
            href: "/financas?aba=garantias",
          }
        : [];
    }),
    ...reasons.flatMap((item) =>
      item.reread_on <= today
        ? {
            id: item.id,
            text:
              item.state === "waiting"
                ? `A espera acabou: ainda quer ${ACTION_VERB[item.action]} ${item.ticker}?`
                : item.state === "done" && item.action === "buy"
                  ? `Hora de reler por que você comprou ${item.ticker}`
                  : `Hora de rever a sua decisão sobre ${item.ticker}`,
            href: "/decisoes",
          }
        : [],
    ),
  ];
}

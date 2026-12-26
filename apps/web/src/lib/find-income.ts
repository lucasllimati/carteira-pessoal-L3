/**
 * "De qual ativo é este dinheiro?": o valor que caiu na conta com uma descrição que não diz o
 * ativo (o reembolso de uma ação alugada, por exemplo) contra os proventos da carteira. Só
 * compara com o que já está na tela; nada sai do computador.
 */
import type { IncomeEventItem } from "./api";
import { toCents } from "./decimal";
import type { CurrencyCode } from "./format";

/** `net`/`gross`: o mesmo valor. `part`: a parte de uma quantidade menor. `close`: parecido. */
export type MatchKind = "net" | "gross" | "part" | "close";
export type IncomeMatch = {
  event: IncomeEventItem;
  kind: MatchKind;
  /** Dias entre o provento e o depósito (0 = o mesmo dia). */
  days: number;
  /** Só em `part`: quantas ações ou cotas dão esse valor. */
  shares: number | null;
};

/** O depósito pode cair um ou dois dias úteis depois; mais que isso é outro provento. */
export const MAX_DAYS = 5;
const MAX_MATCHES = 8;
const CLOSE_SHARE = 0.03;
/** Com centavos por ação, qualquer valor "daria" um número inteiro: aí só lotes de 100. */
const TELLING_UNIT = 10;
const LOT = 100;
const ORDER: readonly MatchKind[] = ["net", "gross", "part", "close"];

const cents = (value: string) => Number(toCents(value));
const dayNumber = (day: string) => Date.parse(`${day}T00:00:00Z`) / 86_400_000;

function compare(
  event: IncomeEventItem,
  paid: number,
): { kind: MatchKind; shares: number | null } | null {
  const net = cents(event.amount);
  if (Math.abs(net - paid) <= 1) return { kind: "net", shares: null };
  if (event.gross_amount && Math.abs(cents(event.gross_amount) - paid) <= 1) {
    return { kind: "gross", shares: null };
  }
  const quantity = Number(event.quantity ?? 0);
  if (quantity > 1 && paid < net) {
    const unit = net / quantity;
    const shares = Math.round(paid / unit);
    const telling = unit >= TELLING_UNIT || shares % LOT === 0;
    if (shares >= 1 && telling && Math.abs(shares * unit - paid) <= 1) {
      return { kind: "part", shares };
    }
  }
  return Math.abs(net - paid) <= net * CLOSE_SHARE ? { kind: "close", shares: null } : null;
}

/** Os proventos que explicam o valor, do mais ao menos provável. */
export function findIncome(
  events: IncomeEventItem[],
  deposit: { day: string; amount: string; currency: CurrencyCode },
): IncomeMatch[] {
  const paid = cents(deposit.amount);
  const day = dayNumber(deposit.day);
  return events
    .flatMap((event): IncomeMatch[] => {
      const days = Math.abs(dayNumber(event.pay_date) - day);
      if (event.currency !== deposit.currency || days > MAX_DAYS) return [];
      const found = compare(event, paid);
      return found ? [{ event, days, ...found }] : [];
    })
    .sort(
      (a, b) =>
        ORDER.indexOf(a.kind) - ORDER.indexOf(b.kind) ||
        a.days - b.days ||
        a.event.ticker.localeCompare(b.event.ticker),
    )
    .slice(0, MAX_MATCHES);
}

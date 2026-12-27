/** Textos e escolhas do Open Finance (Finanças, Bancos). */
import type { BankLink, BankOffer, BankPreview, BankSynced, FinanceAccount } from "./api";
import { addDays } from "./agenda";
import { count, pick } from "./plural";

/** O começo sugerido: nada antes dele é buscado. */
export const FIRST_DAY = "2026-12-01";
const MAX_DAYS = 365; // a Pluggy guarda 12 meses

export const oldestDay = (today: string) => addDays(today, -MAX_DAYS);

/** O mesmo começo das contas já ligadas; na primeira, o sugerido (se ainda couber). */
export function defaultSince(links: BankLink[], today: string): string {
  const wanted = links.at(-1)?.since ?? FIRST_DAY;
  const oldest = oldestDay(today);
  if (wanted < oldest) return oldest;
  return wanted > today ? today : wanted;
}

const CARD = "credit_card";

export const offerLabel = (offer: BankOffer) =>
  ({ [CARD]: "Cartão de crédito", savings: "Poupança" })[offer.kind] ?? "Conta";

/** As contas do app que podem receber esta conta do banco. */
export function accountsFor(
  offer: BankOffer,
  accounts: FinanceAccount[],
  links: BankLink[],
): FinanceAccount[] {
  const taken = new Set(links.map((link) => link.account_id));
  return accounts.filter(
    (account) =>
      !account.archived &&
      !taken.has(account.id) &&
      account.currency === offer.currency &&
      account.kind !== "cash" &&
      (account.kind === CARD) === (offer.kind === CARD),
  );
}

/** O que a leitura trouxe, em poucas frases. */
export function syncedText(items: BankSynced[]): string {
  const sum = (key: "inserted" | "already" | "unread") =>
    items.reduce((total, item) => total + item[key], 0);
  const [fresh, already, unread] = [sum("inserted"), sum("already"), sum("unread")];
  return [
    fresh === 0
      ? "Nenhum lançamento novo."
      : `${count(fresh, "lançamento novo", "lançamentos novos")}.`,
    already > 0 && `${already} já ${pick(already, "estava", "estavam")} no app.`,
    unread > 0 &&
      `${count(unread, "lançamento veio incompleto", "lançamentos vieram incompletos")} e ${pick(unread, "ficou", "ficaram")} de fora.`,
  ]
    .filter(Boolean)
    .join(" ");
}

/** O que há de errado com uma ligação, ou `null` se está tudo certo. */
export function problemText(status: BankLink["status"]): string | null {
  if (status === "renew")
    return "A autorização venceu ou as chaves foram recusadas. Renove na Pluggy e atualize aqui.";
  return status === "failed" ? "A última leitura não deu certo. Tente atualizar de novo." : null;
}

const UUID = /^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$/i;
export const isCode = (text: string) => UUID.test(text.trim());

/** O formato do código, para reconhecer na Pluggy. Inventado. */
export const CODE_EXAMPLE = "3f2b8c1e-7a4d-4e9b-9c55-1d2e3f4a5b6c";
export const NOT_A_CODE =
  "Isso não parece um Item ID. Ele é comprido, com letras e números separados por traços, e fica embaixo do nome do banco na Pluggy.";

/** O que a prévia de uma conta diz: o que entra, o que já estava e o que não deu para ler. */
export function previewText(item: BankPreview): string {
  return [
    item.inserted === 0
      ? "Nenhum lançamento novo."
      : `${pick(item.inserted, "Entra", "Entram")} ${count(item.inserted, "lançamento")}.`,
    item.already > 0 && `${item.already} já ${pick(item.already, "está", "estão")} no app.`,
    item.unread > 0 &&
      `${count(item.unread, "lançamento veio incompleto", "lançamentos vieram incompletos")} e ${pick(item.unread, "fica", "ficam")} de fora.`,
  ]
    .filter(Boolean)
    .join(" ");
}

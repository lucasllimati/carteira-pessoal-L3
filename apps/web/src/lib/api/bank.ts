/** Open Finance. */
import type { CurrencyCode } from "../format";
import { id, jsonRequest, request } from "./client";

// --- Open Finance (ADR 0046) -------------------------------------------------------

/** `renew`: a autorização venceu ou as chaves foram recusadas. */
export type BankStatus = "ok" | "renew" | "failed";
export type BankLink = {
  id: string;
  account_id: string;
  bank: string;
  since: string;
  status: BankStatus;
  /** Última leitura que deu certo. */
  synced_at: string;
  due: boolean;
};
export type BankOverview = { connected: boolean; links: BankLink[] };
export type BankOffer = {
  external_id: string;
  kind: string;
  bank: string;
  currency: string;
  balance: string | null;
  linked_to: string | null;
};
export type BankSynced = {
  account_id: string;
  bank: string;
  status: BankStatus;
  inserted: number;
  already: number;
  unread: number;
};

export const getBanks = () => request<BankOverview>("/finance/bank");
export const saveBankAccess = (client_id: string, client_secret: string) =>
  jsonRequest<void>("/finance/bank/access", "PUT", { client_id, client_secret, consent: true });
export const forgetBankAccess = () => jsonRequest<void>("/finance/bank/access", "DELETE");
export const getBankOffers = (item_id: string) =>
  jsonRequest<BankOffer[]>("/finance/bank/accounts", "POST", { item_id });
/** `name`: o da conta nova; sem ele, o app usa o banco e o tipo. */
export type BankChoice = { external_id: string; account_id: string | null; name?: string };
export const linkBank = (item_id: string, since: string, accounts: BankChoice[]) =>
  jsonRequest<BankSynced[]>("/finance/bank/links", "POST", { item_id, since, accounts });
/** O que ligar traria: nada foi gravado. */
export type BankPreview = {
  external_id: string;
  name: string;
  new_account: boolean;
  inserted: number;
  already: number;
  unread: number;
  currency: CurrencyCode;
  /** Saldo do app depois de ligar. */
  balance: string;
  /** Saldo do banco; nulo no cartão. */
  bank_balance: string | null;
  /** Os mais novos, até 100. */
  lines: { posted_on: string; description: string; amount: string }[];
};
export const previewBank = (item_id: string, since: string, accounts: BankChoice[]) =>
  jsonRequest<BankPreview[]>("/finance/bank/preview", "POST", { item_id, since, accounts });
export const syncBanks = (only_due: boolean) =>
  jsonRequest<BankSynced[]>("/finance/bank/sync", "POST", { only_due });
export const unlinkBank = (linkId: string) =>
  jsonRequest<void>(`/finance/bank/links/${id(linkId)}`, "DELETE");

/** O total das caixinhas na última leitura, por taxa: o banco não diz o nome delas. */
export type BankBoxes = {
  bank: string;
  /** % do CDI; nulo = o banco não disse. */
  cdi_pct: string | null;
  gross: string;
  /** Já sem o imposto. */
  net: string;
  deposits: number;
  seen_at: string;
};
export const getBankBoxes = () => request<BankBoxes[]>("/finance/bank/boxes");

// --- Investimentos do banco contra os do app (Open Finance) ----------------------------------

export type BankInvestments = {
  same: number;
  different: { code: string; name: string; bank_quantity: string; app_quantity: string }[];
  uncompared: { name: string; balance: string | null; currency: CurrencyCode }[];
};
export const compareBankInvestments = () =>
  jsonRequest<BankInvestments>("/finance/bank/investments", "POST");

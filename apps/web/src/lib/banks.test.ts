import { describe, expect, it } from "vitest";

import type { BankLink, BankOffer, BankSynced, FinanceAccount } from "./api";
import { accountsFor, CODE_EXAMPLE, defaultSince, isCode, problemText, syncedText } from "./banks";

const link = (since: string, account_id = "a") => ({ since, account_id }) as BankLink;
const synced = (inserted: number, already = 0, unread = 0) =>
  ({ inserted, already, unread }) as BankSynced;

describe("começo da leitura", () => {
  it("é 01/12/2026, ou o das contas já ligadas", () => {
    expect(defaultSince([], "2026-12-27")).toBe("2026-12-01");
    expect(defaultSince([link("2026-12-15")], "2026-12-27")).toBe("2026-12-15");
  });

  it("não passa de 12 meses nem de hoje", () => {
    expect(defaultSince([], "2028-03-10")).toBe("2027-03-11");
    expect(defaultSince([], "2026-11-20")).toBe("2026-11-20");
  });
});

it("cartão só entra em cartão, na mesma moeda e numa conta livre", () => {
  const own = (id: string, kind: string, currency = "BRL", archived = false) =>
    ({ id, kind, currency, archived }) as FinanceAccount;
  const accounts = [
    own("conta", "checking"),
    own("ligada", "checking"),
    own("dinheiro", "cash"),
    own("dolar", "checking", "USD"),
    own("velha", "checking", "BRL", true),
    own("cartao", "credit_card"),
  ];
  const ids = (kind: string) =>
    accountsFor({ kind, currency: "BRL" } as BankOffer, accounts, [link("x", "ligada")]).map(
      (account) => account.id,
    );
  expect(ids("checking")).toEqual(["conta"]);
  expect(ids("credit_card")).toEqual(["cartao"]);
});

it("diz o que veio, somando as contas", () => {
  expect(syncedText([synced(0)])).toBe("Nenhum lançamento novo.");
  expect(syncedText([synced(1, 1), synced(2, 0, 1)])).toBe(
    "3 lançamentos novos. 1 já estava no app. 1 lançamento veio incompleto e ficou de fora.",
  );
});

it("só fala de problema quando há um", () => {
  expect(problemText("ok")).toBeNull();
  expect(problemText("renew")).toContain("Renove");
  expect(problemText("failed")).toContain("de novo");
});

it("reconhece o código da Pluggy", () => {
  expect(isCode(" 00000000-0000-4000-8000-00000000000a ")).toBe(true);
  expect(isCode("meu-banco")).toBe(false);
  expect(isCode(CODE_EXAMPLE)).toBe(true);
});

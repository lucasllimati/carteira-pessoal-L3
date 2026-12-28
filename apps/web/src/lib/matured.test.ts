import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Holding } from "./api";
import {
  expectedValue,
  matchCredits,
  maturedHoldings,
  monthsToSearch,
  redeemedAmount,
} from "./matured";

const TODAY = "2026-12-27";
const cdb = (id: string, extra: Partial<Holding> = {}) =>
  ({
    id,
    name: id,
    currency: "BRL",
    current_value: "1000.00",
    withdrawals: "0.00",
    as_of: null,
    closed: false,
    maturity_date: "2026-12-18",
    ...extra,
  }) as Holding;
const credit = (id: string, amount: string, extra: Partial<FinanceTransaction> = {}) =>
  ({
    id,
    amount,
    currency: "BRL",
    posted_on: "2026-12-18",
    description: "PIX RECEBIDO",
    transfer_id: null,
    ...extra,
  }) as FinanceTransaction;
const match = (holdings: Holding[], transactions: FinanceTransaction[]) =>
  Object.fromEntries(
    [...matchCredits(holdings, transactions, TODAY)].map(([key, tx]) => [key, tx.id]),
  );

describe("o que venceu", () => {
  it("separa o que espera o resgate do que encerrou há pouco", () => {
    const found = maturedHoldings(
      [
        cdb("vence hoje", { maturity_date: TODAY }),
        cdb("vence amanhã", { maturity_date: "2026-12-28" }),
        cdb("sem prazo", { maturity_date: null }),
        cdb("encerrado", { closed: true }),
        cdb("encerrado antigo", { closed: true, maturity_date: "2026-10-01" }),
      ],
      TODAY,
    );
    expect(found.waiting.map((h) => h.id)).toEqual(["vence hoje"]);
    expect(found.recent.map((h) => h.id)).toEqual(["encerrado"]);
  });

  it("procura só nos meses em que o dinheiro pode ter caído", () => {
    const { waiting } = maturedHoldings(
      [
        cdb("a", { maturity_date: "2026-11-28" }),
        cdb("b"),
        cdb("velho", { maturity_date: "2026-01-10" }),
      ],
      TODAY,
    );
    expect(monthsToSearch(waiting, TODAY)).toEqual(["2026-11", "2026-12"]);
  });

  it("espera o líquido estimado e, sem ele, o último valor", () => {
    const net = { iof: "0.00", income_tax: "20.00", net: "1080.00" };
    const projection = { value_today: "1100.00", at_maturity: null, annual_pct: null };
    expect(expectedValue(cdb("a", { projection: { ...projection, net_today: net } }))).toBe(
      "1080.00",
    );
    expect(expectedValue(cdb("a", { projection }))).toBe("1100.00");
    expect(expectedValue(cdb("a"))).toBe("1000.00");
  });

  it("aceita um texto qualquer só muito perto do valor; falando em resgate, até 30%", () => {
    expect(match([cdb("a")], [credit("t", "1050.00")])).toEqual({ a: "t" });
    expect(match([cdb("a")], [credit("t", "1050.01")])).toEqual({});
    const redeemed = { description: "RESGATE CDB" };
    expect(match([cdb("a")], [credit("t", "1300.00", redeemed)])).toEqual({ a: "t" });
    expect(match([cdb("a")], [credit("t", "1300.01", redeemed)])).toEqual({});
  });

  it("ignora saída, transferência, outra moeda e fora do prazo", () => {
    const transactions = [
      credit("saída", "-1000.00"),
      credit("transferência", "1000.00", { transfer_id: "x" }),
      credit("dólar", "1000.00", { currency: "USD" }),
      credit("antes", "1000.00", { posted_on: "2026-12-16" }),
      credit("depois", "1000.00", { posted_on: "2026-12-29" }),
    ];
    expect(match([cdb("a")], transactions)).toEqual({});
  });

  it("não dá a mesma entrada a dois: o mais parecido leva", () => {
    const holdings = [cdb("a"), cdb("b", { current_value: "1010.00" })];
    expect(match(holdings, [credit("t", "1010.00")])).toEqual({ b: "t" });
    expect(match(holdings, [credit("t", "1010.00"), credit("u", "1001.00")])).toEqual({
      a: "u",
      b: "t",
    });
  });

  it("a entrada já usada num encerrado não volta para outro", () => {
    const used = cdb("encerrado", {
      closed: true,
      withdrawals: "1000.00",
      as_of: "2026-12-18",
    });
    expect(match([used, cdb("a")], [credit("t", "1000.00")])).toEqual({});
    expect(match([used, cdb("a")], [credit("t", "1000.00"), credit("u", "1000.00")])).toEqual({
      a: "u",
    });
  });

  it("o valor do resgate é o do último saldo ou resgate com valor", () => {
    const entry = (kind: "deposit" | "balance" | "close", entry_date: string, amount: string) => ({
      id: kind,
      kind,
      entry_date,
      amount,
      imported: false,
      created_at: "2026-12-18T12:00:00Z",
    });
    expect(
      redeemedAmount([
        entry("balance", "2026-12-18", "1080.00"),
        entry("close", "2026-12-18", "0.00"),
        entry("deposit", "2026-01-05", "1000.00"),
      ]),
    ).toBe("1080.00");
    expect(redeemedAmount([entry("deposit", "2026-01-05", "1000.00")])).toBeNull();
  });
});

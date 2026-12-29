import { describe, expect, it } from "vitest";

import type { BankBoxes, Holding } from "./api";
import {
  canBeBox,
  checkRates,
  draftFromBank,
  draftOfBox,
  groupBoxes,
  readBalance,
  readSplit,
  restOf,
  readBox,
  seenOn,
  staleBoxes,
  valueToday,
} from "./boxes";

const box = (changes: Partial<Holding> = {}): Holding =>
  ({
    id: "b",
    name: "Viagem",
    asset_class: "renda_fixa",
    currency: "BRL",
    institution: "Nubank",
    current_value: "1000.00",
    closed: false,
    imported: false,
    is_box: true,
    is_emergency_reserve: false,
    indexer: { kind: "cdi", rate: "100" },
    projection: { value_today: "1010.00", at_maturity: null, annual_pct: null },
    ...changes,
  }) as Holding;
const bank = (cdi_pct: string | null, gross: string): BankBoxes => ({
  bank: "Nubank",
  cdi_pct,
  gross,
  net: gross,
  deposits: 2,
  seen_at: "2026-12-28T01:30:00Z",
});

describe("caixinhas", () => {
  it("soma o valor de hoje e compara com o banco, taxa por taxa", () => {
    const boxes = [
      box(),
      box({ id: "c", projection: null }),
      box({ id: "d", indexer: { kind: "cdi", rate: "120" } }),
    ];
    const [plain, turbo, unknown] = checkRates(boxes, [
      bank("100", "2510.00"),
      bank("120", "1010.60"),
      bank(null, "5.00"),
    ]);
    expect([plain.mine, plain.gap, plain.matches]).toEqual(["2010.00", "500.00", false]);
    expect([turbo.gap, turbo.matches]).toEqual(["0.60", true]);
    expect(unknown.boxes).toEqual([]);
    expect(valueToday(boxes[1])).toBe("1000.00");
  });

  it("o de outro banco fica fora da conta do Nubank, e a nova nasce com o que falta", () => {
    const boxes = [box(), box({ id: "x", institution: "BTG Pactual" })];
    const [check] = checkRates(boxes, [bank("100", "2510.00")]);
    expect(check.gap).toBe("1500.00");
    expect(draftFromBank(check)).toEqual({
      institution: "Nubank",
      rate: "100",
      balance: "1500,00",
    });
    expect(groupBoxes([...boxes, box({ institution: "nubank " })])).toMatchObject([
      { institution: "Nubank", total: "2020.00" },
      { institution: "BTG Pactual", total: "1010.00" },
    ]);
  });

  it("avisa da que está há mais de 30 dias sem saldo novo", () => {
    const boxes = [box({ as_of: "2026-11-27" }), box({ id: "x", as_of: "2026-11-28" })];
    expect(staleBoxes(boxes, "2026-12-28").map((b) => b.id)).toEqual([boxes[0].id]);
  });

  it("cada banco com as suas: BTG e BTG Pactual são o mesmo", () => {
    const btg = { ...bank("100", "1010.00"), bank: "BTG Pactual" };
    const [check] = checkRates([box({ institution: "BTG" }), box({ id: "n" })], [btg]);
    expect(check).toMatchObject({ mine: "1010.00", matches: true });
  });

  it("o dia da leitura é o de São Paulo", () => {
    expect(seenOn(bank("100", "1.00"))).toBe("2026-12-27");
  });

  it("só o que é digitado, em reais, pode virar caixinha", () => {
    const others = [
      box({ is_box: false }),
      box({ is_box: false, asset_class: "caixa" }),
      box({ is_box: false, imported: true }),
      box({ is_box: false, asset_class: "fundos" }),
      box(),
    ];
    expect(canBeBox(others)).toHaveLength(2);
  });

  it("nova: pede nome, taxa e quanto há hoje", () => {
    const draft = { ...draftOfBox(null), name: "Viagem", balance: "1.000,50" };
    expect(readBox(draft, null)).toMatchObject({
      is_box: true,
      institution: "Nubank",
      indexer: { kind: "cdi", rate: "100" },
      first_entry: { kind: "deposit", amount: "1000.50" },
    });
    expect(readBox({ ...draft, institution: "BTG" }, null)).toMatchObject({ institution: "BTG" });
    expect(readBox({ ...draft, name: " " }, null)).toMatch(/nome/);
    expect(readBox({ ...draft, rate: "301" }, null)).toMatch(/CDI/);
    expect(readBox({ ...draft, balance: "" }, null)).toMatch(/quanto há/);
  });

  it("editar mantém o que a tela não mostra e não mexe no saldo", () => {
    const old = box({ maturity_date: "2027-01-01", tax_regime: "exempt" });
    const input = readBox({ ...draftOfBox(old), description: "" }, old);
    expect(input).toMatchObject({
      maturity_date: "2027-01-01",
      tax_regime: "exempt",
      description: "",
    });
    expect(input).not.toHaveProperty("first_entry");
  });

  it("dividir: ignora a linha vazia, diz o que falta e quanto sobra", () => {
    const empty = { name: "", amount: "" };
    const trip = { name: " Viagem ", amount: "300,50" };
    expect(readSplit("1.000,00", [trip, empty])).toEqual({
      total: "1000.00",
      parts: [{ name: "Viagem", amount: "300.50" }],
    });
    expect(restOf("1.000,00", [trip, empty])).toBe("699.50");
    expect(restOf("1.000,00", [{ name: "", amount: "x" }])).toBeNull();
    expect(readSplit("", [trip])).toMatch(/quanto há/);
    expect(readSplit("1.000,00", [empty])).toMatch(/pelo menos uma/);
    expect(readSplit("1.000,00", [{ name: "", amount: "1" }])).toMatch(/nome/);
    expect(readSplit("1.000,00", [{ name: "IPVA", amount: "0" }])).toMatch(/IPVA/);
    expect(readSplit("300,00", [trip])).toMatch(/somam mais/);
  });

  it("atualizar: o saldo vai antes do que entrou ou saiu", () => {
    expect(readBalance({ balance: "1.510,00", stored: "500", taken: "" })).toEqual([
      { kind: "balance", amount: "1510.00" },
      { kind: "deposit", amount: "500" },
    ]);
    expect(readBalance({ balance: "", stored: "", taken: "" })).toMatch(/quanto há/);
    expect(readBalance({ balance: "1", stored: "x", taken: "" })).toMatch(/inválido/);
  });
});

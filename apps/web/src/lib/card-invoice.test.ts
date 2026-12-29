import { describe, expect, it } from "vitest";

import type { FinanceAccount } from "./api";
import { daysOf, invoiceMonth, mayShift, placeOf, shiftOf } from "./card-invoice";

const card = { closing_day: 28, due_day: 5 };

describe("em que fatura cai a compra", () => {
  it("antes do fechamento, nesta; do dia dele em diante, na seguinte", () => {
    expect(invoiceMonth("2026-12-27", card)).toBe("2027-01");
    expect(invoiceMonth("2026-12-28", card)).toBe("2027-02");
    expect(invoiceMonth("2026-12-09", { closing_day: 10, due_day: 17 })).toBe("2026-12");
  });

  it("o dia que o mês não tem vira o último", () => {
    const last = { closing_day: 31, due_day: 8 };
    expect(invoiceMonth("2027-02-27", last)).toBe("2027-03");
    expect(invoiceMonth("2027-02-28", last)).toBe("2027-04");
  });

  it("perto do fechamento, diz para que lado pode ter ido", () => {
    expect(mayShift("2026-12-25", card)).toBe("1");
    expect(mayShift("2026-12-30", card)).toBe("-1");
    expect(mayShift("2026-12-15", card)).toBeNull();
  });

  it("lê a escolha pelo mês que a API diz", () => {
    expect(shiftOf("2026-12-27", "2027-01-01", card)).toBe("0");
    expect(shiftOf("2026-12-27", "2027-02-01", card)).toBe("1");
    expect(shiftOf("2026-12-28", "2027-01-01", card)).toBe("-1");
    expect(shiftOf("2026-12-28", null, card)).toBe("0");
  });

  it("sem as duas datas, não há fatura a calcular", () => {
    expect(daysOf({ closing_day: 28, due_day: null })).toBeNull();
  });
});

it("onde o lançamento está: no cartão, a fatura do dia da compra ou a escolhida", () => {
  const card = { id: "c", name: "Cartão", kind: "credit_card", closing_day: 5, due_day: 12 };
  const accounts = [
    card,
    { ...card, id: "a", name: "Conta", kind: "checking" },
  ] as FinanceAccount[];
  const at = (account_id: string, invoice: string | null = null) =>
    placeOf({ account_id, posted_on: "2026-11-20", invoice }, accounts);
  expect(at("c")).toBe("Cartão, fatura de dezembro de 2026");
  expect(at("c", "2027-01-01")).toBe("Cartão, fatura de janeiro de 2027");
  expect([at("a"), at("x")]).toEqual(["Conta", null]);
});

import { describe, expect, it } from "vitest";

import type { Loan } from "./api";
import { duration, loanTotals, prepayOrInvest, ratePct } from "./loans";

const LOAN = {
  balance: "100.10",
  next_payment: "10.00",
  interest_left: "5.05",
} as Loan;

describe("dívidas", () => {
  it("soma só as que ainda têm parcela", () => {
    const done = { ...LOAN, next_payment: null, balance: "0.00" };

    expect(loanTotals([LOAN, LOAN, done])).toEqual({
      balance: "200.20",
      payment: "20.00",
      interest: "10.10",
    });
    expect(loanTotals([done])).toBeNull();
  });

  it("escreve a taxa e o prazo em palavras", () => {
    expect([ratePct("12.68"), ratePct("1.50"), ratePct("10.00"), ratePct("100")]).toEqual([
      "12,68",
      "1,5",
      "10",
      "100",
    ]);
    expect([duration(8), duration(12), duration(27), duration(1)]).toEqual([
      "8 meses",
      "1 ano",
      "2 anos e 3 meses",
      "1 mês",
    ]);
  });

  it("compara a taxa da dívida com o rendimento", () => {
    expect(prepayOrInvest("12.68", "10")).toBe("prepay");
    expect(prepayOrInvest("6.00", "10")).toBe("invest");
    expect(prepayOrInvest("10.00", "10")).toBe("same");
    expect(prepayOrInvest("10.00", null)).toBeNull();
  });
});

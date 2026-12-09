import { describe, expect, it } from "vitest";

import type { IncomeCheck } from "./api";
import { checkSummary } from "./income-check";

function result(extra: Partial<IncomeCheck> = {}): IncomeCheck {
  return {
    start: "2025-01-01",
    items: [],
    checked: ["ITSA4"],
    failed: [],
    skipped: [],
    disclaimer: "",
    ...extra,
  };
}

const item = {
  ticker: "ITSA4",
  currency: "BRL" as const,
  status: "missing" as const,
  ex_date: "2026-03-02",
  pay_date: null,
  quantity: "100",
  per_share: "0.2",
  expected: "20.00",
  recorded: null,
};

describe("checkSummary", () => {
  it("sem diferença", () => {
    expect(checkSummary(result())).toBe("Nenhuma diferença encontrada (1 ativo conferido).");
  });

  it("conta as diferenças e avisa quem falhou", () => {
    expect(
      checkSummary(result({ items: [item, item], checked: ["A", "B"], failed: ["PETR4"] })),
    ).toBe(
      "2 diferenças para revisar (2 ativos conferidos). O Yahoo não respondeu para PETR4: tente de novo mais tarde.",
    );
  });

  it("carteira sem ativos", () => {
    expect(checkSummary(result({ checked: [] }))).toBe(
      "Nenhum ativo para conferir nesta carteira.",
    );
  });
});

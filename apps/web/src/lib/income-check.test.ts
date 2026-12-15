import { describe, expect, it } from "vitest";

import type { IncomeCheck } from "./api";
import { checkSummary, fixableItems, historyMessage, missingItems } from "./income-check";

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
  fix_id: null,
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

describe("o que o app pode acertar", () => {
  const fixed = { ...item, status: "different" as const, recorded: "33.00", fix_id: "a1" };
  const items = [item, { ...item, expected: null }, fixed, { ...fixed, fix_id: null }];

  it("separa o que falta do que tem total fixo", () => {
    expect(missingItems(items)).toEqual([item]);
    expect(fixableItems(items)).toEqual([fixed]);
  });

  it("conta o que foi gravado", () => {
    const base = { created: 0, removed: 0, corrected: 0, failed: [], skipped: [] };
    expect(historyMessage({ ...base, created: 366, corrected: 2 })).toBe(
      "366 proventos estimados lançados. 2 proventos passaram a ser por cota.",
    );
    expect(historyMessage({ ...base, created: 1, removed: 1 })).toBe(
      "1 provento estimado lançado. 1 estimado antigo saiu: não batia com o histórico ou com a posição.",
    );
    expect(historyMessage(base)).toBe(
      "Nada novo para gravar. Os estimados que você excluiu não voltam.",
    );
  });
});

import { describe, expect, it } from "vitest";

import type { NoteLine, NotesPreview } from "./api";
import { assignments, choose, defaultChoices, takenElsewhere } from "./brokerage";

function line(status: NoteLine["status"], ...trades: string[]): NoteLine {
  return {
    side: "buy",
    ticker: null,
    title: "EMPRESA INVENTADA ON",
    quantity: "10",
    price: "10",
    value: "100.00",
    fee: "1.00",
    status,
    trade_ids: trades,
    previous_trade_id: null,
  };
}

function preview(...lines: NoteLine[]): NotesPreview {
  const note = {
    key: "n1",
    number: "1",
    trade_date: "2026-03-10",
    settlement_date: "2026-03-12",
    costs: "1.00",
    withheld: "0.00",
    applied: false,
    lines,
  };
  return { notes: [note], trades: [], errors: [] };
}

describe("escolhas da nota", () => {
  it("começa com o que casou sozinho e deixa o resto para a pessoa", () => {
    const found = preview(line("matched", "a"), line("ambiguous", "b", "c"), line("missing"));

    const choices = defaultChoices(found);

    expect(assignments(found, choices)).toEqual([{ note: "n1", line: 0, trade_id: "a" }]);
  });

  it("numa nota já aplicada, traz a escolha feita antes", () => {
    const found = preview({ ...line("ambiguous", "b", "c"), previous_trade_id: "c" });

    expect(assignments(found, defaultChoices(found))).toEqual([
      { note: "n1", line: 0, trade_id: "c" },
    ]);
  });

  it("leva junto as linhas que a B3 juntou num lançamento só", () => {
    const found = preview(line("matched", "a"), line("matched", "a"));

    const skipped = choose(found, defaultChoices(found), "n1", 1, "");
    const back = choose(found, skipped, "n1", 0, "a");

    expect(assignments(found, skipped)).toEqual([]);
    expect(assignments(found, back)).toHaveLength(2);
  });

  it("não oferece duas vezes o mesmo lançamento", () => {
    const found = preview(line("ambiguous", "a", "b"), line("ambiguous", "a", "b"));

    const choices = choose(found, defaultChoices(found), "n1", 0, "a");

    expect(takenElsewhere(found, choices, "n1", 1)).toEqual(new Set(["a"]));
    expect(takenElsewhere(found, choices, "n1", 0)).toEqual(new Set());
  });

  it("não bloqueia o lançamento das linhas do mesmo grupo", () => {
    const found = preview(line("matched", "a"), line("matched", "a"));

    expect(takenElsewhere(found, defaultChoices(found), "n1", 0)).toEqual(new Set());
  });
});

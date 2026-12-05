import { describe, expect, it } from "vitest";

import type { NoteLine, NotesPreview } from "./api";
import {
  assignments,
  batchLimit,
  choose,
  defaultChoices,
  needsAttention,
  readable,
  takenElsewhere,
  tally,
} from "./brokerage";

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
    file: 0,
    number: "1",
    trade_date: "2026-03-10",
    settlement_date: "2026-03-12",
    costs: "1.00",
    withheld: "0.00",
    applied: false,
    lines,
  };
  return { files: [{ notes: 1, error: null, code: null }], notes: [note], trades: [], errors: [] };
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

describe("vários arquivos de uma vez", () => {
  const files = (...sizes: number[]) => sizes.map((size, i) => ({ name: `${i}.pdf`, size }));
  const MB = 1024 * 1024;

  it("barra o envio que passa dos limites antes de mandar", () => {
    expect(batchLimit(files(MB, MB))).toBeNull();
    expect(batchLimit(files(...Array<number>(31).fill(1)))).toContain("30");
    expect(batchLimit(files(1, 3 * MB))).toContain("1.pdf");
    expect(batchLimit(files(...Array<number>(6).fill(1.9 * MB)))).toContain("10 MB");
  });

  it("grava só com os arquivos que a prévia leu, na mesma ordem", () => {
    const found: NotesPreview = {
      ...preview(),
      files: [
        { notes: 1, error: null, code: null },
        { notes: 0, error: "Senha do PDF incorreta.", code: "wrong_password" },
        { notes: 0, error: null, code: null },
      ],
    };

    expect(readable(["a", "b", "c"], found)).toEqual(["a", "c"]);
  });

  it("conta o que casou, o que pede escolha e o que falta", () => {
    const found = preview(line("matched", "a"), line("ambiguous", "b", "c"), line("missing"));

    expect(tally(found)).toEqual({ matched: 1, ambiguous: 1, missing: 1 });
    expect(needsAttention(found.notes[0])).toBe(true);
    expect(needsAttention(preview(line("matched", "a")).notes[0])).toBe(false);
  });
});

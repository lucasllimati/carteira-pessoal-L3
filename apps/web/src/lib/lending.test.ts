import { describe, expect, it } from "vitest";

import type { LendingSaved } from "@/lib/api";
import { fileProblems, savedMessage, sheetNotes } from "@/lib/lending";

const result: LendingSaved = {
  saved: 2,
  repeated: 1,
  files: [
    { contracts: 3, error: null, code: null },
    { contracts: 0, error: "não é um PDF.", code: null },
  ],
  errors: [{ file: 0, line: 2, message: "um contrato tem campo faltando." }],
  warnings: [{ file: 0, line: 1, message: "o resumo não bate." }],
};

describe("savedMessage", () => {
  it("says what was added and what was already there", () => {
    expect(savedMessage(result)).toBe("2 contratos gravados. 1 já estava gravado.");
  });

  it("handles a send with nothing new", () => {
    expect(savedMessage({ ...result, saved: 0, repeated: 3 })).toBe(
      "Nada novo. 3 já estavam gravados.",
    );
  });
});

describe("problems of a send", () => {
  it("names the file that was not read", () => {
    expect(fileProblems(result, ["a.pdf", "b.pdf"])).toEqual(["b.pdf: não é um PDF."]);
  });

  it("names the file and the sheet of errors and warnings", () => {
    expect(sheetNotes(result, ["a.pdf", "b.pdf"])).toEqual([
      "a.pdf, folha 2: um contrato tem campo faltando.",
      "a.pdf, folha 1: o resumo não bate.",
    ]);
  });
});

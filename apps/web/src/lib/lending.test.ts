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
    expect(savedMessage({ ...result, files: [] })).toBe(
      "2 contratos gravados. 1 já estava gravado.",
    );
  });

  it("handles a send with nothing new", () => {
    expect(savedMessage({ ...result, saved: 0, repeated: 3, files: [] })).toBe(
      "Nada novo. 3 já estavam gravados.",
    );
  });
});

describe("a send with refused files", () => {
  const refused = { contracts: 0, error: "senha errada.", code: "pdf_password" };

  it("does not call it nothing new when no file was read", () => {
    const none = { ...result, saved: 0, repeated: 0, files: [refused, refused] };
    expect(savedMessage(none)).toBe("2 arquivos não foram lidos.");
  });

  it("says how many were left out along with what was saved", () => {
    expect(savedMessage({ ...result, files: [refused] })).toBe(
      "2 contratos gravados. 1 já estava gravado. 1 arquivo não foi lido.",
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

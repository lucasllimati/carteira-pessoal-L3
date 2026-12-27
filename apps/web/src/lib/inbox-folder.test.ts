import { describe, expect, it } from "vitest";

import { canWatchFolder, markOf, unseen } from "./inbox-folder";

const file = (name: string, lastModified: number, content = "x") =>
  new File([content], name, { lastModified });

describe("pasta de notas e extratos", () => {
  it("mostra só os tipos que o app lê, do mais novo ao mais antigo", () => {
    const files = [
      file("a.xlsx", 1),
      file("nota.PDF", 3),
      file("foto.png", 4),
      file("vazio.csv", 5, ""),
      file("conta.ofx", 2),
    ];
    expect(unseen(files, []).map((f) => f.name)).toEqual(["nota.PDF", "conta.ofx", "a.xlsx"]);
  });

  it("o visto some; o mesmo nome com outro conteúdo volta", () => {
    const old = file("a.xlsx", 1);
    expect(unseen([old], [markOf(old)])).toEqual([]);
    expect(unseen([file("a.xlsx", 9, "novo")], [markOf(old)])).toHaveLength(1);
  });

  it("sem suporte no navegador, a tela não oferece", () => {
    expect(canWatchFolder()).toBe(false);
  });
});

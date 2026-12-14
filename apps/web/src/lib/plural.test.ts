import { describe, expect, it } from "vitest";

import { count, pick } from "./plural";

describe("count", () => {
  it("põe o número com a palavra no singular só quando é um", () => {
    expect(count(1, "lançamento")).toBe("1 lançamento");
    expect(count(3, "lançamento")).toBe("3 lançamentos");
    expect(count(0, "lançamento")).toBe("0 lançamentos");
  });

  it("aceita o plural irregular", () => {
    expect(count(1, "ação", "ações")).toBe("1 ação");
    expect(count(2, "item", "itens")).toBe("2 itens");
    expect(count(2, "linha com problema", "linhas com problema")).toBe("2 linhas com problema");
  });
});

describe("pick", () => {
  it("escolhe a forma pela quantidade, para concordar verbos e adjetivos", () => {
    expect(pick(1, "mudou", "mudaram")).toBe("mudou");
    expect(pick(4, "mudou", "mudaram")).toBe("mudaram");
    expect(pick(0, "novo", "novos")).toBe("novos");
  });
});

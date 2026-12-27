import { describe, expect, it } from "vitest";

import { accountHint, byKindAndName, kindOptions } from "./account-kinds";

const a = (kind: "checking" | "savings" | "credit_card", name = "x") => ({ kind, name });

describe("tipos de conta", () => {
  it("oferece só os tipos que existem, com quantos há", () => {
    expect(kindOptions([a("checking"), a("credit_card"), a("credit_card")])).toEqual([
      { value: "all", label: "Todas", count: 3 },
      { value: "checking", label: "Contas", count: 1 },
      { value: "credit_card", label: "Cartões", count: 2 },
    ]);
  });

  it("com um tipo só, não há o que filtrar", () => {
    expect(kindOptions([a("checking"), a("checking")])).toEqual([]);
  });

  it("ordena por tipo e depois por nome", () => {
    const list = [a("credit_card", "Azul"), a("checking", "Zeta"), a("checking", "Ágata")];
    expect(list.sort(byKindAndName).map((item) => item.name)).toEqual(["Ágata", "Zeta", "Azul"]);
  });

  it("diz o tipo e o final, se houver", () => {
    expect(accountHint({ kind: "credit_card", last4: "1234" })).toBe(
      "Cartão de crédito · final 1234",
    );
    expect(accountHint({ kind: "savings", last4: null })).toBe("Poupança");
  });
});

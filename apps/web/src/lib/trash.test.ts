import { describe, expect, it } from "vitest";

import { trashDaysLeft, trashKind, trashName } from "./trash";

describe("lixeira", () => {
  it("diz o que cada item é", () => {
    expect(trashKind({ kind: "trade", side: "sell", count: 1 })).toBe("Venda");
    expect(trashKind({ kind: "trade", side: "buy", count: 3 })).toBe("Compras e vendas");
    expect(trashKind({ kind: "income", side: "jcp", count: 1 })).toBe("JCP");
    expect(trashKind({ kind: "transaction", side: null, count: 1 })).toBe("Lançamento de Finanças");
  });

  it("apagados juntos mostram quantos", () => {
    expect(trashName({ name: "ITSA4", count: 3 })).toBe("ITSA4 e mais 2");
    expect(trashName({ name: "ITSA4", count: 1 })).toBe("ITSA4");
  });

  it("conta os dias que faltam", () => {
    const now = new Date("2026-12-27T12:00:00Z");
    expect(trashDaysLeft("2027-01-26T12:00:00Z", now)).toBe("mais 30 dias");
    expect(trashDaysLeft("2026-12-28T13:00:00Z", now)).toBe("mais 1 dia");
    expect(trashDaysLeft("2026-12-27T20:00:00Z", now)).toBe("sai hoje");
  });
});

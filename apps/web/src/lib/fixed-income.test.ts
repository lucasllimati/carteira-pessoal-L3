import { describe, expect, it } from "vitest";

import { describeIndexer, parseIndexer, parseTreasury } from "./fixed-income";

describe("parseIndexer", () => {
  it("sem tipo não há indexador", () => {
    expect(parseIndexer("", "110")).toBeNull();
  });

  it("aceita vírgula e devolve o texto decimal", () => {
    expect(parseIndexer("cdi", "110,5")).toEqual({ kind: "cdi", rate: "110.5" });
    expect(parseIndexer("ipca", "0")).toEqual({ kind: "ipca", rate: "0" });
    expect(parseIndexer("selic", "0,1160")).toEqual({ kind: "selic", rate: "0.1160" });
  });

  it("recusa taxa fora da faixa ou com casas demais", () => {
    expect(typeof parseIndexer("cdi", "0")).toBe("string");
    expect(typeof parseIndexer("cdi", "301")).toBe("string");
    expect(typeof parseIndexer("prefixed", "100,01")).toBe("string");
    expect(typeof parseIndexer("ipca", "31")).toBe("string");
    // Taxa cheia do ano no lugar do adicional: "Selic + 14,25%" é engano.
    expect(typeof parseIndexer("selic", "14,25")).toBe("string");
    expect(typeof parseIndexer("cdi", "100,12345")).toBe("string");
    expect(typeof parseIndexer("cdi", "abc")).toBe("string");
  });
});

describe("parseTreasury", () => {
  it("exige vencimento e quantidade positiva em centésimos", () => {
    expect(parseTreasury("", "1", "")).toBeNull();
    expect(parseTreasury("ipca", "2,37", "2035-05-15")).toEqual({ bond: "ipca", quantity: "2.37" });
    expect(typeof parseTreasury("ipca", "2,37", "")).toBe("string");
    expect(typeof parseTreasury("ipca", "0", "2035-05-15")).toBe("string");
    expect(typeof parseTreasury("ipca", "1,001", "2035-05-15")).toBe("string");
  });
});

describe("describeIndexer", () => {
  it("escreve como a pessoa fala", () => {
    expect(describeIndexer({ kind: "cdi", rate: "110" })).toBe("110% do CDI");
    expect(describeIndexer({ kind: "prefixed", rate: "12.5" })).toBe("12,5% ao ano");
    expect(describeIndexer({ kind: "ipca", rate: "6" })).toBe("IPCA + 6% ao ano");
    expect(describeIndexer({ kind: "selic", rate: "0.116" })).toBe("Selic + 0,116% ao ano");
  });
});

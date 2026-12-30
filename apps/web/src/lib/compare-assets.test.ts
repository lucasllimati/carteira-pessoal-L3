import { describe, expect, it } from "vitest";

import type { Position } from "./api";
import { comparedCodes, ownLines, withCode } from "./compare-assets";

const position = (ticker: string, over: Partial<Position> = {}): Position =>
  ({
    ticker,
    asset_class: "acoes",
    currency: "BRL",
    market_value: "1000.00",
    total_cost: "800.00",
    average_cost: "8.00",
    weight_pct: "10.00",
    income_received: "50.00",
    total_return_pct: "31.25",
    ...over,
  }) as Position;

const list = [
  position("ITSA4"),
  position("HGLG11", { weight_pct: "30", asset_class: "fiis" }),
  position("MXRF11", { weight_pct: "5", asset_class: "fiis" }),
];
const codes = (query: string, positions = list) =>
  comparedCodes(positions, new URLSearchParams(query));

describe("comparedCodes", () => {
  it("aceita ativos de fora da carteira, sem repetir e até cinco", () => {
    expect(codes("ativos=wege3,AAPL,WEGE3")).toEqual(["WEGE3", "AAPL"]);
    expect(codes("ativos=A1,B1,C1,D1,E1,F1")).toHaveLength(5);
    expect(codes("ativos=%5EBVSP,ITSA4")).toEqual(["ITSA4"]);
  });
  it("completa com o maior da mesma classe, e os links antigos continuam valendo", () => {
    expect(codes("")).toEqual(["HGLG11", "MXRF11"]);
    expect(codes("a=ITSA4")).toEqual(["ITSA4", "HGLG11"]);
    expect(codes("a=itsa4&b=MXRF11")).toEqual(["ITSA4", "MXRF11"]);
    expect(codes("", [])).toEqual([]);
  });
  it("quem tirou os ativos não os vê voltar sozinhos", () => {
    expect(codes("ativos=ITSA4")).toEqual(["ITSA4"]);
    expect(codes("ativos=")).toEqual([]);
  });
});

describe("withCode", () => {
  it("põe o código ou diz por que não dá", () => {
    expect(withCode(["ITSA4"], " wege3 ")).toEqual(["ITSA4", "WEGE3"]);
    expect(withCode(["ITSA4"], "itsa4")).toContain("já está");
    expect(withCode(["A1", "B1", "C1", "D1", "E1"], "F1")).toContain("até 5");
    expect(withCode([], "^BVSP")).toContain("código");
  });
});

describe("ownLines", () => {
  it("traz o que a pessoa tem, com traço para quem é de fora", () => {
    const lines = ownLines(["ITSA4", "WEGE3"], list, false);
    expect(lines.find((l) => l.label === "Peso na carteira")?.values).toEqual(["10,00%", "—"]);
    expect(ownLines(["WEGE3"], list, false)).toEqual([]);
  });
  it("com os valores ocultos, o que é da pessoa não aparece", () => {
    const text = JSON.stringify(ownLines(["ITSA4"], list, true));
    expect(text).not.toContain("1.000,00");
    expect(text).not.toContain("31,25");
  });
});

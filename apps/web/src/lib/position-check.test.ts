import { describe, expect, it } from "vitest";

import { comparePositions, readPasted, readQuantity } from "./position-check";

const own = (ticker: string, quantity: string, currency: "BRL" | "USD" = "BRL") => ({
  ticker,
  quantity,
  currency,
});

describe("posição contra a B3", () => {
  it("lê a quantidade com ponto ou vírgula", () => {
    expect(["100", "1.234", "1.234,5", "1,234.5", "0,125", "10,5"].map(readQuantity)).toEqual([
      100, 1234, 1234.5, 1234.5, 0.125, 10.5,
    ]);
    expect(readQuantity("R$ 10")).toBeNull();
  });

  it("usa as colunas do cabeçalho, soma corretoras e junta o fracionário", () => {
    const text = [
      "Produto\tInstituição\tCódigo de Negociação\tQuantidade\tValor",
      "ITSA4 - ITAUSA\tA\tITSA4\t100\t900",
      "ITSA4 - ITAUSA\tB\tITSA4F\t5\t45",
      "\t\t\tTotal\t945",
    ].join("\n");
    const pasted = readPasted(text);
    expect([...pasted.quantities]).toEqual([["ITSA4", 105]]);
    expect(pasted.ignored).toHaveLength(1);
  });

  it("sem cabeçalho, vale o primeiro número depois do código", () => {
    expect([...readPasted("mxrf11 200 10,05\nBBAS3;30").quantities]).toEqual([
      ["MXRF11", 200],
      ["BBAS3", 30],
    ]);
  });

  it("diz o que é diferente e o que falta de cada lado, sem o exterior", () => {
    const found = comparePositions(
      [own("ITSA4", "100"), own("BBAS3", "30"), own("MXRF11", "7"), own("AAPL", "2", "USD")],
      readPasted("ITSA4 100\nBBAS3 40\nPETR4 1"),
    );
    expect(found).toEqual({
      same: 1,
      different: [
        { ticker: "BBAS3", there: 40, here: 30 },
        { ticker: "MXRF11", there: 0, here: 7 },
        { ticker: "PETR4", there: 1, here: 0 },
      ],
    });
  });
});

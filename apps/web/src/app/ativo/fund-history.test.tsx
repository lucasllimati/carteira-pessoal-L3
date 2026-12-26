import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FundHistory, FundMonth } from "@/lib/api";

import { FundHistoryBody } from "./fund-history";

const month = (key: string, ratio: string | null): FundMonth => ({
  month: key,
  book_value: "10.00",
  price: ratio === null ? null : "9.00",
  price_to_book: ratio,
  holders: 10,
});

const render = (months: FundMonth[], average: string | null = null) => {
  const data: FundHistory = {
    ticker: "ZZZZ11",
    quotes_requested: true,
    months,
    average_price_to_book: average,
  };
  return renderToStaticMarkup(<FundHistoryBody data={data} />);
};

describe("Histórico do fundo", () => {
  it("resume o P/VP com a média, o menor e o maior", () => {
    const html = render(
      [month("2025-11", "0.800"), month("2026-10", "1.100"), month("2026-11", "0.950")],
      "0.950",
    );
    for (const text of ["P/VP médio", "0,95", "0,80", "novembro de 2025", "1,10", "0,00%"]) {
      expect(html).toContain(text);
    }
  });

  it("sem cotações mostra só o valor patrimonial", () => {
    const html = render([month("2026-10", null), month("2026-11", null)]);
    expect(html).toContain("Valor patrimonial da cota");
    expect(html).not.toContain("P/VP médio");
    expect(html).not.toContain("Preço no fim do mês");
  });

  it("sem meses diz que a CVM não tem", () => {
    expect(render([])).toContain("não tem meses anteriores");
  });
});

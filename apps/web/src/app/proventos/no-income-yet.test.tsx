import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { incomeCurrencies } from "@/lib/income-yield";

import { NoIncomeYet } from "./income-view";

describe("Proventos em dólar", () => {
  it("o dólar aparece com ativos em dólar, mesmo sem provento gravado", () => {
    const brl = { currency: "BRL" } as const;
    const usd = { currency: "USD" } as const;
    expect(incomeCurrencies([brl], [brl, usd, usd])).toEqual(["BRL", "USD"]);
    expect(incomeCurrencies([usd], [])).toEqual(["USD"]);
    expect(incomeCurrencies([brl], [brl])).toEqual(["BRL"]);
  });

  it("sem provento na moeda, diz por que e oferece a busca", () => {
    const tickers = ["AAPL", "EQIX", "MSFT", "O", "SGOV", "TSLA", "VOO"];
    const html = renderToStaticMarkup(
      <NoIncomeYet currency="USD" tickers={tickers} onSearch={() => undefined} />,
    );
    expect(html).toContain("Nenhum provento em dólar ainda");
    expect(html).toContain("Você tem 7 ativos em dólar (AAPL, EQIX, MSFT, O, SGOV, TSLA…)");
    expect(html).toContain("já sem os 30%");
    expect(html).toContain("Buscar proventos");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { LendingIncome } from "./annual-tax";

const LENDING = {
  settlements: 2,
  gross: "20.00",
  withheld: "4.41",
  net: "15.19",
  reason: "Ficha Rendimentos Sujeitos à Tributação Exclusiva/Definitiva",
};

describe("LendingIncome", () => {
  it("mostra o líquido para a ficha, a remuneração e o imposto retido", () => {
    const html = renderToStaticMarkup(<LendingIncome lending={LENDING} hidden={false} />);
    expect(html).toContain("15,19");
    expect(html).toContain("20,00");
    expect(html).toContain("4,41");
    expect(html).toContain("2 liquidações");
    expect(html).toContain("Tributação Exclusiva/Definitiva");
  });

  it("oculta os valores", () => {
    const html = renderToStaticMarkup(<LendingIncome lending={LENDING} hidden />);
    expect(html).not.toContain("15,19");
  });
});

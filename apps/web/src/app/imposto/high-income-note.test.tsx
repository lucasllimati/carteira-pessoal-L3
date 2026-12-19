import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { HighIncomeNote } from "./high-income-note";

const WITHHOLDING = [
  { payer: "AAAA", month: "2026-05-01", total: "60000.00", withholding: "6000.00" },
];
const TAX = { base: "900000.00", threshold: "600000.00", rate: "5.00" };

describe("HighIncomeNote", () => {
  it("sem aviso não mostra nada", () => {
    const html = renderToStaticMarkup(
      <HighIncomeNote data={{ withholding: [], minimum_tax: null }} hidden={false} />,
    );
    expect(html).toBe("");
  });

  it("mostra a retenção do mês e o IRPFM, com o aviso do contador", () => {
    const html = renderToStaticMarkup(
      <HighIncomeNote data={{ withholding: WITHHOLDING, minimum_tax: TAX }} hidden={false} />,
    );
    expect(html).toContain("AAAA");
    expect(html).toContain("maio de 2026");
    expect(html).toMatch(/6\.000,00/);
    expect(html).toContain("5,00%");
    expect(html).toContain("Confira com um contador; regras podem mudar.");
  });

  it("oculta os valores", () => {
    const html = renderToStaticMarkup(
      <HighIncomeNote data={{ withholding: WITHHOLDING, minimum_tax: TAX }} hidden />,
    );
    expect(html).not.toMatch(/6\.000,00/);
    expect(html).not.toContain("5,00%");
  });
});

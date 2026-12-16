import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { yearComparisons } from "@/lib/returns";

import { YearTable } from "./returns-card";

const years = [
  { year: 2026, portfolio: "12.00", cdi: "10.00", ipca: null, gain: "0.00", income: "0.00" },
];
const series = [
  { key: "portfolio" as const, name: "Bolsa" },
  { key: "cdi" as const, name: "CDI" },
  { key: "ipca" as const, name: "IPCA" },
];
const html = (hidden = false, shown = series) =>
  renderToStaticMarkup(
    <YearTable
      rows={yearComparisons(
        years,
        shown.map((s) => s.key),
      )}
      series={shown}
      hidden={hidden}
    />,
  );

describe("YearTable", () => {
  it("mostra o ano, o índice e a diferença, sem a coluna do índice sem dado", () => {
    expect(html()).toContain("+12,00%");
    expect(html()).toContain("+2,00 p.p.");
    expect(html()).not.toContain("IPCA");
  });

  it("some sem índice marcado e esconde os números com os valores", () => {
    expect(html(false, series.slice(0, 1))).toBe("");
    expect(html(true)).not.toMatch(/12,00|10,00|2,00|text-gain/);
  });
});

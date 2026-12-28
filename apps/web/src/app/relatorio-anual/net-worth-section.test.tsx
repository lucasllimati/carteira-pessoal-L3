import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { NetWorthYear } from "./net-worth-section";

const part = { label: "Total", start: "100.00", end: "150.00", diff: "50.00" };
const html = (parts: Parameters<typeof NetWorthYear>[0]["parts"], hidden = false) =>
  renderToStaticMarkup(
    <NetWorthYear parts={parts} year={2025} partial={false} hidden={hidden} />,
  ).replace(/\u00a0/g, " ");

describe("o patrimônio todo no ano", () => {
  it("mostra início, fim e a diferença em palavras", () => {
    for (const text of ["R$ 100,00", "R$ 150,00", "R$ 50,00 a mais"])
      expect(html([part])).toContain(text);
  });

  it("sem começo não inventa; sem histórico avisa; oculto não mostra número", () => {
    expect(html([{ ...part, start: null, diff: null }])).toContain("—");
    expect(html(null)).toContain("Sem histórico do patrimônio em 2025");
    expect(html([part], true)).not.toMatch(/\d+,\d\d|a mais/);
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { growthText, RealGrowth } from "./real-growth-card";

const GROWTH = {
  first: "2025-12",
  last: "2026-11",
  before: "100.00",
  now: "125.00",
  pct: "25.0",
  before_real: "110.00",
  now_real: "126.50",
  real_pct: "15.0",
};
const text = (hidden = false) =>
  renderToStaticMarkup(<RealGrowth growth={GROWTH} hidden={hidden} />).replaceAll("\u00a0", " ");

describe("RealGrowth", () => {
  it("diz se a renda cresceu, perdeu ou só acompanhou", () => {
    expect(growthText("15.0")).toContain("cresceu 15,0% acima");
    expect(growthText("-2.5")).toContain("perdeu 2,5% para");
    expect(growthText("0.0")).toContain("só acompanhou");
  });

  it("mostra os dois períodos com e sem a correção e esconde tudo", () => {
    expect(text()).toContain("R$ 110,00");
    expect(text()).toContain("novembro de 2026");
    expect(text(true)).not.toMatch(/1[012][0-9],|15,0|25,0/);
  });
});

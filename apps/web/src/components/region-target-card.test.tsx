import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { regionSplit } from "@/lib/region";

import { RegionBar } from "./region-target-card";

const split = (target: string | null) => {
  const found = regionSplit(
    { nacional: "8000.00", internacional: "0.00" },
    { nacional: "0.00", internacional: "400.00" },
    "5.00",
    target,
  );
  if (!found) throw new Error("sem divisão");
  return found;
};
const html = (target: string | null, hidden = false) =>
  renderToStaticMarkup(<RegionBar split={split(target)} target={target} hidden={hidden} />).replace(
    /\u00a0/g,
    " ",
  );

describe("RegionBar", () => {
  it("mostra os dois lados e quanto falta para a meta", () => {
    const page = html("30");

    for (const text of ["Brasil", "80,00%", "Exterior", "20,00%", "meta 30,00%", "R$ 1.000,00"])
      expect(page).toContain(text);
    expect(page).toContain("Faltam");
  });

  it("sem meta não fala em falta nem sobra", () => {
    expect(html(null)).not.toMatch(/Faltam|passou|meta/);
  });

  it("acima da meta diz quanto passou", () => {
    expect(html("10")).toContain("O exterior passou da meta em");
    expect(html("10")).toContain("R$ 1.000,00");
  });

  it("com os valores ocultos não mostra dinheiro", () => {
    expect(html("30", true)).not.toContain("1.000,00");
    expect(html("30", true)).not.toContain("8.000,00");
  });
});

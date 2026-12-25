import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ExemptionNote } from "./exemption-card";

const GAUGE = {
  sales: "12500.00",
  limit: "20000.00",
  remaining: "7500.00",
  exceeded: false,
  percent: 62,
};
const text = (gauge: typeof GAUGE, hidden = false) =>
  renderToStaticMarkup(<ExemptionNote gauge={gauge} hidden={hidden} />)
    .replace(/<[^>]+>/g, "")
    .replace(/\u00a0/g, " ");

describe("isenção do mês na Visão geral", () => {
  it("diz quanto ainda cabe", () => {
    expect(text(GAUGE)).toContain("Ainda cabem R$ 7.500,00 com o lucro isento");
  });

  it("avisa quando passou do limite", () => {
    const over = { ...GAUGE, sales: "21000.00", remaining: "0.00", exceeded: true, percent: 100 };
    expect(text(over)).toContain("passaram do limite de R$ 20.000,00");
  });

  it("não aparece no mês sem venda de ações", () => {
    expect(text({ ...GAUGE, sales: "0.00" })).toBe("");
  });

  it("com os valores ocultos, não diz nem se passou", () => {
    const hidden = text({ ...GAUGE, exceeded: true }, true);
    expect(hidden).toContain("Valores ocultos");
    expect(hidden).not.toMatch(/12\.500|7\.500|passaram/);
  });
});

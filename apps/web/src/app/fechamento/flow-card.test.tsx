import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { FlowBars } from "./flow-card";

const FLOW = {
  income: "1000.00",
  expense: "600.00",
  categories: [{ key: "m", label: "Mercado", total: "400.00" }],
  invested: "300.00",
};
const text = (flow = FLOW, hidden = false) =>
  renderToStaticMarkup(<FlowBars flow={flow} hidden={hidden} />).replaceAll("\u00a0", " ");

describe("FlowBars", () => {
  it("vai do que entrou ao que virou investimento", () => {
    for (const part of [
      "Entrou",
      "Mercado",
      "Outros gastos",
      "Virou investimento",
      "Ficou na conta",
    ]) {
      expect(text()).toContain(part);
    }
    expect(text()).toContain("40,0");
    expect(text()).toContain("R$ 100,00");
  });

  it("diz quando parte veio do que já existia e esconde os valores", () => {
    expect(text({ ...FLOW, invested: "500.00" })).toContain("Veio do que você já tinha");
    expect(text(FLOW, true)).not.toMatch(/1\.000|40,0|width:40/);
  });
});

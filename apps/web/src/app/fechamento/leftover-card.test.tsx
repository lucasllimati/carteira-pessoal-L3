import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { LeftoverSteps } from "./leftover-card";

const STEPS = [
  {
    key: "loan-a",
    label: "Adiantar Carro",
    amount: "400.00",
    why: "cobra 24,5% ao ano",
    href: "/financas?aba=dividas",
  },
  { key: "invest", label: "Investir", amount: "100.00", why: "o que resta", href: "/carteira" },
];
const text = (steps: typeof STEPS, hidden = false) =>
  renderToStaticMarkup(<LeftoverSteps leftover="500.00" steps={steps} hidden={hidden} />)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("para onde vai o que sobrou", () => {
  it("mostra a ordem, o motivo e o aviso", () => {
    const shown = text(STEPS);

    expect(shown).toContain("Uma ordem para os R$ 500,00 que sobraram no mês");
    expect(shown).toContain("1. Adiantar Carro cobra 24,5% ao ano R$ 400,00");
    expect(shown).toContain("não uma recomendação de investimento");
  });

  it("oculto, não mostra valor nem taxa", () => {
    expect(text(STEPS, true)).not.toMatch(/400|500|24,5/);
  });

  it("sem passo, não ocupa a tela", () => {
    expect(text([])).toBe("");
  });
});

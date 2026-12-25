import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { HealthInput } from "@/lib/health";

import { HealthCard } from "./health-card";

const INPUT: HealthInput = {
  finance: {
    month: "2026-12",
    closed: [
      {
        month: "2026-11",
        currency: "BRL",
        income: "5000.00",
        expense: "4500.00",
      },
    ],
  },
  reserve: { current_value: "4500.00", locked_value: "0.00" },
  loans: [],
  monthlyIncome: null,
  positions: [],
};
const text = (input: HealthInput, hidden = false) =>
  renderToStaticMarkup(<HealthCard input={input} hidden={hidden} />)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("cartão da saúde financeira", () => {
  it("mostra a nota, os critérios e o que mais a aumenta", () => {
    const shown = text(INPUT);

    // Reserva 5, sobra 13 e dívida 20 de 75 pontos.
    expect(shown).toContain("51 de 100 No caminho");
    expect(shown).toContain("Aproximar a reserva de 6 meses de gastos");
    expect(shown).toContain("1 mês · alvo 6 meses de gastos");
    expect(shown).toContain("Falta: proventos recebidos; investimentos");
  });

  it("oculto, não mostra a nota nem os critérios", () => {
    expect(text(INPUT, true)).not.toMatch(/51|1 mês|10,0%|Aproximar/);
  });

  it("com pouco dado, diz o que falta em vez de uma nota", () => {
    const shown = text({
      ...INPUT,
      finance: null,
      positions: [{ weight_pct: "100.00", asset_class: "acoes" }],
    });

    expect(shown).toContain("A nota aparece com 3 critérios medidos");
    expect(shown).not.toContain("de 100");
  });

  it("sem nada para medir, não ocupa a tela", () => {
    expect(text({ ...INPUT, finance: null })).toBe("");
  });
});

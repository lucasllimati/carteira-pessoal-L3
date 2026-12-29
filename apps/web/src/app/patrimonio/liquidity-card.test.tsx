import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { liquidityOf } from "@/lib/liquidity";

import { LiquidityCard } from "./liquidity-card";

const money = liquidityOf({
  cash: "1000.00",
  cards: "-300.00",
  reserve: { current_value: "5000.00", locked_value: "0.00" },
  holdings: [],
  stocks: "2000.00",
  abroad: "0.00",
  today: "2026-12-29",
});
const shown = (income: string | null, expense: string | null, hidden = false) =>
  renderToStaticMarkup(
    <LiquidityCard
      money={money}
      flow={{ income, expense }}
      incomplete={false}
      withoutDollars={false}
      hidden={hidden}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("quanto dá para usar", () => {
  it("mostra os prazos e o teste com a média da pessoa", () => {
    const text = shown("3000.00", "2900.00");
    expect(text).toMatch(/Dá para usar em poucos dias R\$\s7\.700,00/);
    // Renda de 2.100: faltam 800 por mês, 4.800 em 6 meses; à mão há 5.700.
    expect(text).toMatch(/Aguenta 6 meses só com o que está disponível hoje: usa R\$\s4\.800,00/);
  });

  it("sem gastos, diz o que falta para testar", () => {
    expect(shown(null, null)).toContain("Falta um mês fechado com gastos");
  });

  it("com os valores ocultos, nenhum valor aparece", () => {
    expect(shown("3000.00", "2900.00", true)).not.toMatch(/\d\.\d{3},\d{2}/);
  });
});

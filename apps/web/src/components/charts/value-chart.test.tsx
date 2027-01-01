import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ValueChart } from "./value-chart";

const points = ["2026-11-30", "2026-12-01"].map((key) => ({
  key,
  label: "dez/26",
  title: key,
  market: 100,
  invested: 100,
  marketText: "mercado 100",
  investedText: "aplicado 100",
}));
const draw = (investedOnly?: boolean) =>
  renderToStaticMarkup(
    <ValueChart
      points={points}
      ariaLabel="Evolução"
      formatTick={String}
      investedOnly={investedOnly}
    />,
  );

describe("ValueChart", () => {
  it("desenha as duas séries", () => {
    const html = draw();
    expect(html).toContain("Valor de mercado");
    expect(html).toContain("stroke-series-1");
    expect(html).toContain("stroke-series-2");
  });

  it("mostra o lucro ou prejuízo do dia em dinheiro, ao lado do percentual", () => {
    const html = (marketText: string, investedOnly = false) =>
      renderToStaticMarkup(
        <ValueChart
          points={[{ ...points[0], market: 90, marketText, gainText: "-R$ 10,00" }]}
          ariaLabel="Evolução"
          formatTick={String}
          investedOnly={investedOnly}
        />,
      );
    expect(html("R$ 90,00")).toContain("-10,00%");
    expect(html("R$ 90,00")).toContain("Lucro ou prejuízo");
    expect(html("R$ 90,00")).toContain("-R$ 10,00");
    expect(html("R$ 90,00", true)).not.toContain("Lucro ou prejuízo");
    expect(draw()).not.toContain("Lucro ou prejuízo");
  });

  it("sem cotações, só o aplicado: nada de mercado com o mesmo número", () => {
    const html = draw(true);
    expect(html).toContain("Valor aplicado");
    expect(html).toContain("stroke-series-2");
    expect(html).not.toMatch(/[Vv]alor de mercado|mercado 100|series-1|Diferença/);
  });

  it("longe do zero a escala se aproxima e avisa; perto dele, começa no zero", () => {
    const html = (market: number) =>
      renderToStaticMarkup(
        <ValueChart
          points={[points[0], { ...points[1], market }]}
          ariaLabel="Evolução"
          formatTick={(value) => `tick ${value}`}
        />,
      );
    expect(html(130)).toContain("A escala não começa no zero");
    expect(html(130)).not.toContain("tick 0<");
    expect(html(500)).toContain("tick 0<");
    expect(html(500)).not.toContain("A escala não começa no zero");
  });
});

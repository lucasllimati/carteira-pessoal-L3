import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ChartTip, tipSide, topParts } from "./chart-tip";
import { ColumnChart } from "./column-chart";
import { ValueChart } from "./value-chart";

describe("lado da caixinha", () => {
  it("fica no lado com espaço, sem passar por cima do ponto", () => {
    expect(tipSide(10)).toEqual({ left: "calc(10% + 12px)" });
    expect(tipSide(90)).toEqual({ right: "calc(10% + 12px)" });
    expect(tipSide(75, 5)).toEqual({ right: "calc(30% + 12px)" });
  });

  it("destaca a primeira linha", () => {
    const html = renderToStaticMarkup(
      <ChartTip tip={{ title: "dezembro", rows: [{ name: "Valor", value: "R$ 10,00" }] }} x={0} />,
    );
    expect(html).toContain("dezembro");
    expect(html).toContain("font-semibold");
  });
});

describe("partes da pilha", () => {
  const parts = (sizes: number[]) => sizes.map((size, i) => ({ name: `p${i}`, size }));

  it("tira as partes zeradas e mantém a ordem quando cabem", () => {
    expect(topParts(parts([3, 0, 5])).shown.map((p) => p.name)).toEqual(["p0", "p2"]);
    expect(topParts(parts([1, 2, 3, 4, 5])).rest).toBe(0);
  });

  it("com muitas, ficam as quatro maiores e a contagem do resto", () => {
    const { shown, rest } = topParts(parts([1, 6, 2, 5, 3, 4]));
    expect(shown.map((p) => p.size)).toEqual([6, 5, 4, 3]);
    expect(rest).toBe(2);
  });
});

describe("faixa embaixo do gráfico", () => {
  const point = {
    key: "2026-12-01",
    label: "dez",
    title: "1 de dezembro",
    market: 110,
    invested: 100,
    marketText: "R$ 110,00",
    investedText: "R$ 100,00",
  };
  const draw = (marketText: string) =>
    renderToStaticMarkup(
      <ValueChart points={[{ ...point, marketText }]} ariaLabel="Evolução" formatTick={String} />,
    );

  it("sem nada escolhido, mostra o ponto mais recente com a diferença", () => {
    expect(draw("R$ 110,00")).toContain("Diferença");
  });

  it("com os valores ocultos, não mostra a diferença", () => {
    expect(draw("R$ ••••")).not.toContain("Diferença");
  });

  it("colunas: um só ponto de parada do Tab", () => {
    const column = (key: string) => ({ key, label: key, title: key, values: [1], texts: ["1"] });
    const html = renderToStaticMarkup(
      <ColumnChart
        columns={["a", "b", "c"].map(column)}
        series={[{ name: "Recebido", colorClass: "bg-series-1" }]}
        ariaLabel="Proventos"
        formatTick={String}
      />,
    );
    expect(html.match(/tabindex="0"/g)).toHaveLength(1);
    expect(html.match(/tabindex="-1"/g)).toHaveLength(2);
  });
});

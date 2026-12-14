import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ColumnChart, type ChartColumn } from "./column-chart";

const columns: ChartColumn[] = [
  { key: "2026-11", label: "nov", title: "novembro", values: [120], texts: ["R$ 120,00"] },
  { key: "2026-12", label: "dez", title: "dezembro", values: [80], texts: ["R$ 80,00"] },
];

const render = (hidden: boolean) =>
  renderToStaticMarkup(
    createElement(ColumnChart, {
      columns,
      series: [{ name: "Recebido", colorClass: "bg-series-1" }],
      ariaLabel: "Proventos por mês",
      formatTick: (value: number) => String(value),
      hidden,
    }),
  );

describe("ColumnChart com ocultar valores", () => {
  it("mostra o aviso e não desenha colunas nem valores", () => {
    const html = render(true);
    expect(html).toContain("Gráfico escondido junto com os valores");
    expect(html).not.toContain("bg-series-1");
    expect(html).not.toContain("R$ 120,00");
  });

  it("sem ocultar, desenha as colunas", () => {
    const html = render(false);
    expect(html).toContain("bg-series-1");
    expect(html).not.toContain("Gráfico escondido");
  });
});

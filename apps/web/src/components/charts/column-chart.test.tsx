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

it("reserva espaço acima das colunas só quando há valor escrito", () => {
  const draw = (valueLabels?: (string | null)[]) =>
    renderToStaticMarkup(
      createElement(ColumnChart, {
        columns: [{ key: "a", label: "jan", title: "Janeiro", values: [120], texts: ["R$ 120"] }],
        series: [{ name: "Recebido", colorClass: "bg-chart" }],
        ariaLabel: "Proventos",
        formatTick: String,
        valueLabels,
      }),
    );
  expect(draw(["R$ 120"])).toContain("relative h-56 mt-4");
  expect(draw([null])).not.toContain("mt-4");
  expect(draw()).not.toContain("mt-4");
});

it("empilha quantas partes vierem, com a ponta arredondada só na de cima", () => {
  const html = renderToStaticMarkup(
    createElement(ColumnChart, {
      columns: [
        { key: "a", label: "jan", title: "Janeiro", values: [50, 30, 20], texts: ["a", "b", "c"] },
        { key: "b", label: "fev", title: "Fevereiro", values: [40, 0, 0], texts: ["a", "—", "—"] },
      ],
      series: ["um", "dois", "tres"].map((name) => ({ name, colorClass: `cor-${name}` })),
      ariaLabel: "Proventos",
      formatTick: String,
      stacked: true,
    }),
  );
  const bars = html.match(/<span class="absolute left-1\/2 w-\[58%\][^>]*>/g) ?? [];

  expect(bars).toHaveLength(4); // três partes em janeiro e uma em fevereiro
  expect(bars.map((bar) => bar.includes("rounded-t-[4px]"))).toEqual([false, false, true, true]);
  // O teto é o da pilha (100), e a terceira parte começa em 80% da altura.
  expect(bars[2]).toContain("bottom:calc(80% + 2px)");
});

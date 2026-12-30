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

describe("Ver em tabela", () => {
  const draw = (table?: boolean, hidden = false) =>
    renderToStaticMarkup(
      createElement(ColumnChart, {
        columns,
        series: [{ name: "Recebido", colorClass: "bg-series-1" }],
        ariaLabel: "Proventos por mês",
        formatTick: String,
        table,
        hidden,
      }),
    );

  it("começa fechada, com os números ao alcance do leitor de tela", () => {
    const html = draw();
    expect(html).toContain("Ver em tabela");
    expect(html).toContain('aria-expanded="false"');
    expect(html).toMatch(/class="sr-only"><table/);
  });

  it("sem o botão onde a tela já tem a tabela, mas o leitor de tela continua lendo", () => {
    const html = draw(false);
    expect(html).not.toContain("Ver em tabela");
    expect(html).toContain("<table");
  });

  it("some com os valores ocultos", () => {
    expect(draw(true, true)).not.toContain("Ver em tabela");
  });
});

it("na tabela, o mês mais novo vem primeiro; na previsão, os meses seguem em ordem", () => {
  const order = (keys: string[]) => {
    const html = renderToStaticMarkup(
      createElement(ColumnChart, {
        columns: keys.map((key) => ({
          key,
          label: key,
          title: `m${key}`,
          values: [1],
          texts: ["1"],
        })),
        series: [{ name: "Recebido", colorClass: "bg-series-1" }],
        ariaLabel: "Proventos por mês",
        formatTick: String,
      }),
    );
    const table = html.slice(html.indexOf("<tbody"));
    return table.indexOf(`m${keys[0]}`) < table.indexOf(`m${keys[1]}`);
  };
  expect(order(["2024-01", "2024-02"])).toBe(false);
  expect(order(["2998-01", "2998-02"])).toBe(true);
});

it("com ganho e perda, a parte negativa desce do eixo e a escala tem os dois lados", () => {
  const html = renderToStaticMarkup(
    createElement(ColumnChart, {
      signed: true,
      columns: [
        { key: "a", label: "jan", title: "Janeiro", values: [30, -10], texts: ["30", "-10"] },
      ],
      series: [
        { name: "Ações", colorClass: "", color: "red" },
        { name: "FIIs", colorClass: "", color: "blue" },
      ],
      markers: [20],
      ariaLabel: "Ganho",
      formatTick: String,
    }),
  );
  expect(html).toMatch(/style="bottom:calc\([^"]*background:red/);
  expect(html).toMatch(/style="top:calc\([^"]*background:blue/);
  expect(html).toContain(">-10<");
});

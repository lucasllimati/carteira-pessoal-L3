import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { changeFrom, columnHelp, indexHelp, valueHelp } from "./chart-help";
import { ColumnChart } from "./column-chart";

describe("como ler", () => {
  it("explica só o que o gráfico tem", () => {
    const base = { columnName: "Mês", diverging: false, stacked: false, peak: null };
    expect(columnHelp({ ...base, series: [{ name: "Recebido" }] })).toHaveLength(2);

    const full = columnHelp({
      columnName: "Ano",
      diverging: true,
      stacked: false,
      peak: "2025: R$ 10,00",
      series: [{ name: "Compras" }, { name: "Vendas" }, { name: "Média", kind: "mark" }],
    }).join(" ");
    expect(full).toContain("Cada coluna é um ano");
    expect(full).toContain("Compras sobe acima da linha; Vendas desce");
    expect(full).toContain("O traço marca: Média.");
    expect(full).toContain("Maior coluna: 2025: R$ 10,00.");
  });

  it("usa os nomes das linhas e mantém siglas", () => {
    expect(valueHelp({ market: "Valor de mercado", invested: "CDI" })[0]).toBe(
      "Uma linha é valor de mercado; a outra é CDI.",
    );
    expect(indexHelp(true, "Sua carteira")[1]).toBe("A linha mais grossa é: Sua carteira.");
  });
});

describe("changeFrom", () => {
  const now = { key: "2026-11", size: 150 };
  it("compara com a coluna anterior", () => {
    expect(changeFrom({ size: 100 }, now, "2026-12-26")).toBe("+50,0%");
    expect(changeFrom({ size: 200 }, now, "2026-12-26")).toBe("-25,0%");
  });
  it("não compara sem base nem com o mês ou ano em curso", () => {
    expect(changeFrom(undefined, now, "2026-12-26")).toBeNull();
    expect(changeFrom({ size: 0 }, now, "2026-12-26")).toBeNull();
    expect(changeFrom({ size: 100 }, now, "2026-11-10")).toBeNull();
    expect(changeFrom({ size: 100 }, { key: "2026", size: 1 }, "2026-11-10")).toBeNull();
  });
});

it("o gráfico de colunas traz a legenda, o como ler e a comparação", () => {
  const html = renderToStaticMarkup(
    <ColumnChart
      columns={[
        { key: "2020-01", label: "jan", title: "janeiro", values: [100], texts: ["R$ 100"] },
        { key: "2020-02", label: "fev", title: "fevereiro", values: [120], texts: ["R$ 120"] },
      ]}
      series={[{ name: "Recebido", colorClass: "bg-chart" }]}
      ariaLabel="Proventos"
      formatTick={String}
      compare
    />,
  );
  expect(html).toContain("Como ler este gráfico");
  expect(html).toContain("Maior coluna: fevereiro: R$ 120.");
  expect(html).toContain("Contra o mês anterior");
  expect(html).toContain("+20,0%");
});

import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { YearChart, type YearRow } from "./year-chart";

// Dez/26: R$ 4.800 previstos (R$ 1.800 com orçamento, R$ 3.000 sem) contra um orçamento de 2.000.
const rows: YearRow[] = [
  {
    month: "2026-12",
    installments: "300.00",
    budget: "2000.00",
    planned: "4500.00",
    total: "4800.00",
    hasBudget: true,
    room: "200.00",
    inside: "1800.00",
    outside: "3000.00",
  },
  {
    month: "2027-01",
    installments: "0.00",
    budget: "0.00",
    planned: "4800.00",
    total: "4800.00",
    hasBudget: false,
    room: "-4800.00",
    inside: "0.00",
    outside: "4800.00",
  },
];

// O Intl põe um espaço especial depois do "R$": troca por um comum para comparar o texto.
const render = (byBudget: boolean, hidden = false, data = rows) =>
  renderToStaticMarkup(createElement(YearChart, { rows: data, byBudget, hidden })).replace(
    /[\u00a0\u202f]/g,
    " ",
  );

describe("YearChart", () => {
  it("com orçamento, divide a coluna no que tem orçamento e no resto, e descreve o traço", () => {
    const html = render(true);

    expect(html).toContain("Previsto com orçamento");
    expect(html).toContain("Sem orçamento");
    expect(html).toContain("Orçamento");
    // As parcelas deixam de ser uma série e passam para a dica.
    expect(html).not.toContain("Previsto e recorrentes");
    // A dica de dez/26, na ordem: o que tem orçamento, o resto, o orçamento, o total, as
    // parcelas e a folga.
    expect(html).toContain(
      "dezembro de 2026: R$ 1.800,00, R$ 3.000,00, R$ 2.000,00, Total do mês R$ 4.800,00, " +
        "Parcelas R$ 300,00, Folga no orçamento R$ 200,00",
    );
    // Mês sem orçamento: a coluna inteira é "Sem orçamento" e não há traço.
    expect(html).toContain(
      "janeiro de 2027: R$ 0,00, R$ 4.800,00, não definido, Total do mês R$ 4.800,00, " +
        "Parcelas R$ 0,00, Folga no orçamento —",
    );
  });

  it("desenha o traço do orçamento contra a parte de baixo, não contra o total", () => {
    const html = render(true);

    // Eixo até R$ 5 mil: 1.800 com orçamento = 36% de altura, o traço de R$ 2.000 em 40%
    // (acima da parte de baixo, ou seja, dentro do orçamento) e só um traço, o de dez/26.
    expect(html).toContain("bottom:0%;height:max(2px, 36%)");
    expect(html.match(/bottom:40%/g)).toHaveLength(1);
    expect(html.match(/h-0\.5 w-\[78%\]/g)).toHaveLength(1);
    // As cores validadas, sem cinza.
    expect(html).toContain("bg-series-1");
    expect(html).toContain("bg-series-2");
    expect(html).not.toContain("bg-muted");
  });

  it("sem nenhum orçamento, mantém a divisão de sempre em previsto e parcelas", () => {
    const html = render(false, false, [
      { ...rows[1], installments: "300.00", planned: "4500.00", total: "4800.00" },
    ]);

    expect(html).toContain("Previsto e recorrentes");
    expect(html).toContain("Parcelas");
    expect(html).not.toContain("Previsto com orçamento");
  });

  it("com os valores ocultos, não desenha colunas nem mostra dinheiro", () => {
    const html = render(true, true);

    expect(html).toContain("Gráfico escondido junto com os valores");
    expect(html).not.toContain("R$ 1.800,00");
    expect(html).not.toContain("bg-series-1");
  });
});

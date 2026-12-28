import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { WeekMoney } from "./week-money-card";

const html = (expense: string, usual: string | null, hidden = false) =>
  renderToStaticMarkup(
    <WeekMoney money={{ income: "0.00", expense, usual }} hidden={hidden} />,
  ).replace(/\u00a0/g, " ");

describe("dinheiro do dia a dia na semana", () => {
  it("diz quanto saiu e compara com uma semana comum", () => {
    expect(html("150.00", "100.00")).toContain("São R$ 50,00 a mais do que uma semana comum");
    expect(html("100.00", "100.00")).toContain("Igual a uma semana comum");
    expect(html("100.00", null)).not.toContain("semana comum");
  });

  it("sem lançamento, lembra do extrato; com valores ocultos, nenhum número", () => {
    expect(html("0.00", null)).toContain("falta importar o extrato");
    expect(html("150.00", "100.00", true)).not.toMatch(/\d+,\d\d/);
  });
});

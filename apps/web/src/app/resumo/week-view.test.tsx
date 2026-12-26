import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { WeekIncomeCard } from "./week-view";

const row = (ticker: string, income: string) => ({
  ticker,
  asset_class: "acoes" as const,
  start: "0.00",
  end: "0.00",
  money_in: "0.00",
  income,
  gain: income,
});
const html = (rows: ReturnType<typeof row>[], hidden = false) =>
  renderToStaticMarkup(<WeekIncomeCard assets={rows} currency="BRL" hidden={hidden} />).replace(
    /\u00a0/g,
    " ",
  );

describe("WeekIncomeCard", () => {
  it("mostra o total e cada ativo que pagou", () => {
    const page = html([row("ITSA4", "20.00"), row("BBAS3", "5.50"), row("PETR4", "0.00")]);

    for (const text of ["R$ 25,50", "ITSA4", "BBAS3"]) expect(page).toContain(text);
    expect(page).not.toContain("PETR4");
  });

  it("sem provento, diz isso; com valores ocultos, nenhum número", () => {
    expect(html([row("PETR4", "0.00")])).toContain("Nenhum provento caiu");
    expect(html([row("ITSA4", "20.00")], true)).not.toMatch(/\d+,\d\d/);
  });
});

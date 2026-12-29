import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { IncomeOverview } from "@/lib/api";

import { DependenceCard } from "./dependence-card";

const tickers = [
  { ticker: "ITSA4", last_12_months: "900.00" },
  { ticker: "BBAS3", last_12_months: "300.00" },
] as IncomeOverview["tickers"];
const text = (hidden: boolean) =>
  renderToStaticMarkup(
    <DependenceCard
      tickers={tickers}
      money={(value) => (hidden ? "•••••" : `R$ ${value}`)}
      hidden={hidden}
    />,
  ).replace(/<[^>]+>/g, " ");

it("diz quanto sobra por mês sem o maior pagador", () => {
  expect(text(false)).toMatch(/Se ITSA4 parar\s+R\$ 25\.00\s+por mês, em vez de R\$ 100\.00/);
});

it("oculto, nem valor nem parte aparece", () => {
  expect(text(true)).not.toMatch(/900|75[.,]0/);
});

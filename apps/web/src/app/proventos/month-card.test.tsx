import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { IncomeMonth } from "@/lib/income-month";

import { MonthPanel } from "./month-card";

const month: IncomeMonth = {
  received: "5.00",
  sure: "10.00",
  guess: "20.00",
  total: "35.00",
  assets: [
    {
      ticker: "AAAA11",
      received: "0.00",
      sure: "0.00",
      guess: "20.00",
      total: "20.00",
      days: [],
      why: "repete jan/26",
    },
    {
      ticker: "BBBB11",
      received: "5.00",
      sure: "10.00",
      guess: "0.00",
      total: "15.00",
      days: ["2027-01-15"],
      why: null,
    },
  ],
};
const show = (found: IncomeMonth, hidden = false) =>
  renderToStaticMarkup(
    <MonthPanel
      month={found}
      today="2027-01-10"
      money={(value) => (hidden ? "••" : value)}
      hidden={hidden}
      onAnnounced={() => undefined}
    />,
  );

it("mostra as três partes, de onde veio cada uma e o botão só em quem é projeção", () => {
  const html = show(month);
  expect(html).toContain("O que esperar em janeiro de 2027");
  expect(html).toContain("projeção 20.00 (repete jan/26)");
  expect(html).toContain("caiu 5.00 · confirmado 10.00, em 15/01/2027");
  expect(html.match(/Lançar o valor anunciado de/g)).toHaveLength(1);
});

it("oculto, sem valores nem barra; sem nada no mês, não aparece", () => {
  const html = show(month, true);
  expect(html).not.toContain("20.00");
  expect(html).not.toContain("width:");
  expect(show({ ...month, assets: [] })).toBe("");
});

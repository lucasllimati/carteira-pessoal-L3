import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { CashRelief } from "./cash-relief-card";

const months = [
  { month: "2026-12", installments: "300.00" },
  { month: "2027-01", installments: "100.00" },
];
const html = (list: typeof months, hidden = false) =>
  renderToStaticMarkup(<CashRelief months={list} loans={[]} hidden={hidden} />);

it("diz quando e quanto fica livre", () => {
  const text = html(months).replace(/<[^>]+>/g, " ");
  expect(text).toMatch(/Parcelas do cartão\s+· a partir de janeiro/i);
  expect(text).toMatch(/R\$\s200,00\s+por mês/);
  expect(html(months, true)).not.toContain("200,00");
});

it("sem parcela nenhuma, some", () => {
  expect(html(months.map((item) => ({ ...item, installments: "0.00" })))).toBe("");
});

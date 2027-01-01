import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { FixedIncomeOutcome } from "@/lib/api";
import { compareInput, START_ROWS } from "@/lib/fixed-income-compare";

import { CompareResult } from "./compare-result";

const outcome = (net: string, tax: string, gross: string): FixedIncomeOutcome => ({
  net,
  gross,
  income_tax: tax,
  iof: "0.00",
  net_annual_pct: "10.00",
  cdb_cdi_pct: "100.00",
});

it("compara com a primeira opção, diz quem passa na frente e destaca cada prazo", () => {
  const rows = START_ROWS.slice(0, 2);
  const input = compareInput({ amount: "1000", until: "2029-01-04", rows }, "2027-01-04");
  if (typeof input === "string") throw new Error(input);
  const html = renderToStaticMarkup(
    <CompareResult
      rows={rows}
      input={input}
      comparison={{
        today: "2027-01-04",
        premises: null,
        results: [outcome("1200.00", "35.00", "1235.00"), outcome("1210.00", "11.00", "1221.00")],
        curve: [
          { until: "2028-01-04", nets: ["1100.00", "1090.00"] },
          { until: "2029-01-04", nets: ["1200.00", "1210.00"] },
        ],
      }}
    />,
  ).replace(/\u00a0/g, " ");

  expect(html).toContain("+R$ 10,00 contra CDB · 100% do CDI");
  expect(html).toContain("Rende R$ 210,00 para você e R$ 11,00 de imposto");
  expect(html).toContain("04/01/2028: CDB · 100% do CDI");
  expect(html).toContain("04/01/2029: LCI/LCA · 90% do CDI");
  // Um ano: o CDB; dois anos: a letra.
  expect(html).toMatch(/R\$ 1\.100,00<span class="sr-only"> \(maior do prazo\)/);
  expect(html).toMatch(/R\$ 1\.210,00<span class="sr-only"> \(maior do prazo\)/);
});

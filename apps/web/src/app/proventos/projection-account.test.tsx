import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { IncomeProjectionBasis } from "@/lib/api";
import { assetsOutlook } from "@/lib/income-projection";
import { outlookAsset, outlookMonth } from "@/lib/income-projection-fixture";

import { Account, AccountValue } from "./projection-account";

const month = (when: string, normal: string, value: string) =>
  outlookMonth(
    when,
    outlookAsset({
      expected: value,
      projected: value,
      low: "80.00",
      projected_low: "80.00",
      per_share: {
        basis: "last_year",
        normal,
        low: "0.80",
        eventual: "0",
        low_month: "2024-06",
      } satisfies IncomeProjectionBasis,
    }),
  );
const [asset] = assetsOutlook([
  month("2027-01", "1.00", "100.00"),
  month("2027-02", "1.10", "110.00"),
]);
const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

it("mostra embaixo do valor quanto por cota foi usado", () => {
  const cell = (column: "expected" | "low", hidden = false) =>
    text(<AccountValue asset={asset} column={column} currency="BRL" hidden={hidden} />);
  expect(cell("expected")).toContain("2 × R$ 1,00 a R$ 1,10 por cota");
  expect(cell("low")).toContain("2 × R$ 0,80 por cota");
  expect(cell("expected", true)).not.toMatch(/\d/);
});

it("abre a conta mês a mês, com a mesma explicação uma vez só", () => {
  const normal = text(<Account asset={asset} column="expected" currency="BRL" />);
  expect(normal).toContain("100 cotas de hoje × valor por cota");
  expect(normal).toMatch(/repete jan.*26 R\$ 1,00 R\$ 100,00/);
  expect(normal).toContain("Soma de 2 meses R$ 210,00");
  const low = text(<Account asset={asset} column="low" currency="BRL" />);
  expect(low.match(/menor valor em 3 anos, de/g)).toHaveLength(1);
});

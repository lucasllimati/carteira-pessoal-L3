import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { IncomeGroup } from "@/lib/api";
import type { PaidAsset } from "@/lib/income-paid";

import { PaidAccount, PaidValue } from "./paid-account";

const group = { key: "TAEE11", total: "120.00", monthly_average: "10.00" } as IncomeGroup;
const paid: PaidAsset = {
  months: [
    { month: "2026-08", amount: "80.00", unit: "0.80", estimated: true },
    { month: "2026-05", amount: "40.00", unit: "0.40", estimated: false },
  ],
  unit: {
    count: 2,
    average: "0.60",
    min: { month: "2026-05", unit: "0.40" },
    max: { month: "2026-08", unit: "0.80" },
  },
};
const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

it("explica as duas médias e o por cota", () => {
  const box = text(<PaidAccount group={group} paid={paid} months={12} currency="BRL" />);
  expect(box).toContain("R$ 120,00 ÷ 12 meses do período");
  expect(box).toMatch(/Média de quando pagou R\$ 60,00 R\$ 120,00 ÷ 2 meses com provento/);
  expect(box).toContain("Média por cota R$ 0,60");
  expect(box).toContain("R$ 0,40 e R$ 0,80");
  expect(box).toContain("estimado");
});

it("oculto, não abre a conta", () => {
  const html = renderToStaticMarkup(
    <PaidValue
      group={group}
      paid={paid}
      months={12}
      currency="BRL"
      value="•••••"
      name="total"
      hidden
    />,
  );
  expect(html).toBe("•••••");
});

import { expect, it } from "vitest";

import type { Recurring, RecurringSuggestion } from "./api";
import type { FinanceCategory } from "./finance";
import { yearlyCosts, yearlyTotal } from "./yearly-cost";

const item = (over: Partial<Recurring>) =>
  ({
    id: "r",
    description: "Streaming",
    account_id: "brl",
    category_id: "ass",
    amount: "-30.00",
    every_months: 1,
    end: null,
    ...over,
  }) as Recurring;
const with_ = {
  categories: [{ id: "ass", name: "Assinaturas" }] as FinanceCategory[],
  accounts: new Set(["brl"]),
  month: "2026-12",
};

it("vezes por ano, assinaturas primeiro, sem entrada, outra moeda nem o que acabou", () => {
  const rows = yearlyCosts(
    [
      item({ id: "aluguel", category_id: "casa", amount: "-1000.00" }),
      item({ id: "video" }),
      item({ id: "seguro", category_id: null, amount: "-600.00", every_months: 12 }),
      item({ id: "salario", amount: "5000.00" }),
      item({ id: "dolar", account_id: "usd" }),
      item({ id: "acabou", end: "2026-11" }),
    ],
    [
      { pattern: "MUSICA", category_id: "ass", amount: "20.00", every_months: 1 },
    ] as RecurringSuggestion[],
    with_,
  );
  expect(rows.map((r) => [r.key, r.yearly, r.found])).toEqual([
    ["video", "360.00", false],
    ["found-MUSICA", "240.00", true],
    ["aluguel", "12000.00", false],
    ["seguro", "600.00", false],
  ]);
  expect(yearlyTotal(rows.filter((r) => r.subscription))).toBe("600.00");
});

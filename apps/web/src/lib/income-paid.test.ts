import { expect, it } from "vitest";

import type { IncomeEventItem } from "./api";
import { type PaidFilters, paidByAsset } from "./income-paid";

const event = (over: Partial<IncomeEventItem>) =>
  ({
    pay_date: "2026-05-10",
    ticker: "KNRI11",
    kind: "rendimento",
    amount: "10.00",
    per_unit: "1.00",
    source: "import",
    ...over,
  }) as IncomeEventItem;
const every: PaidFilters = { start: "2026-01", end: "2026-12", kinds: [], codes: [] };
const mainOf = (code: string) => (code === "KNRI13" ? "KNRI11" : code);
const paid = (events: IncomeEventItem[], filters: Partial<PaidFilters> = {}) =>
  paidByAsset(events, { ...every, ...filters }, mainOf, "2026-12-29").get("KNRI11");

it("junta o mês e tira média, menor e maior por cota só dos meses que pagaram", () => {
  const found = paid([
    event({}),
    event({ pay_date: "2026-05-20", per_unit: "0.50", amount: "5.00" }),
    event({ pay_date: "2026-06-10", per_unit: "0.90", amount: "9.00", source: "auto" }),
  ]);
  expect(found?.months).toEqual([
    { month: "2026-06", amount: "9.00", unit: "0.90000000", estimated: true },
    { month: "2026-05", amount: "15.00", unit: "1.50000000", estimated: false },
  ]);
  expect(found?.unit).toEqual({
    count: 2,
    average: "1.20000000",
    min: { month: "2026-06", unit: "0.90000000" },
    max: { month: "2026-05", unit: "1.50000000" },
  });
});

it("recibo soma no valor e não no por cota; sem as cotas da época, não há por cota", () => {
  expect(
    paid([event({}), event({ ticker: "KNRI13", amount: "2.00", per_unit: "0.20" })])?.months,
  ).toEqual([{ month: "2026-05", amount: "12.00", unit: "1.00000000", estimated: false }]);
  expect(paid([event({}), event({ per_unit: null })])?.unit).toBeNull();
});

it("respeita período, tipo e o que ainda não caiu", () => {
  const events = [
    event({ pay_date: "2025-12-10" }),
    event({ pay_date: "2026-12-30" }),
    event({ kind: "jcp" }),
  ];
  expect(paid(events, { kinds: ["rendimento"] })).toBeUndefined();
  expect(paid(events)?.months).toHaveLength(1);
});

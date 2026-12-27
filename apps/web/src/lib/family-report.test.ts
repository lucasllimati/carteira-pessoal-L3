import { expect, it } from "vitest";

import type { FamilyReport, ReportWorth } from "./api";
import { goalCurrent, worthChange } from "./family-report";

const worth = (total: string, accounts: string | null = "0.00"): ReportWorth => ({
  month: "2026-11",
  investments: total,
  accounts,
  cards: accounts,
  total,
});
const report = (over: Partial<FamilyReport> = {}): FamilyReport => ({
  month: "2026-11",
  portfolio_name: null,
  owner_email: null,
  worth: worth("1500.10"),
  previous: worth("2000.00"),
  has_dollars: false,
  income: [],
  monthly_income: "7.50",
  goals: [],
  finance: null,
  ...over,
});

it("compara com o mês anterior, e nada sem os dois", () => {
  expect(worthChange(report())).toBe("-499.90");
  expect(worthChange(report({ previous: null }))).toBeNull();
});

it("só mede a meta quando o número está completo", () => {
  expect(goalCurrent("net_worth", report())).toBe("1500.10");
  expect(goalCurrent("passive_income", report())).toBe("7.50");
  expect(goalCurrent("net_worth", report({ worth: worth("100.00", null) }))).toBeNull();
  expect(goalCurrent("net_worth", report({ has_dollars: true }))).toBeNull();
  expect(goalCurrent("passive_income", report({ has_dollars: true }))).toBeNull();
});

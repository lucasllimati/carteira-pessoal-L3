import { expect, it } from "vitest";

import type { FamilyReport, ReportWorth } from "./api";
import { goalCurrent, longChange, reportSentences, worthChange } from "./family-report";

const worth = (total: string, accounts: string | null = "0.00"): ReportWorth => ({
  month: "2026-11",
  investments: total,
  stocks: total,
  holdings: "0.00",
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
  history: [],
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

const month = (name: string, total: string | null, income: string, spent: string | null) => ({
  month: name,
  worth: total,
  income,
  earned: spent && "5000.00",
  spent,
});
const history = [
  month("2026-07", null, "0.00", null),
  month("2026-08", "1000.00", "10.00", "2000.00"),
  month("2026-09", "1200.00", "20.00", "3000.00"),
  month("2026-10", "2000.00", "30.00", "4000.00"),
  month("2026-11", "1500.10", "50.00", "2500.00"),
];
const full = report({
  history,
  income: [{ currency: "BRL", amount: "50.00" }],
  finance: {
    month: "2026-11",
    balances: [],
    flows: [{ month: "2026-11", currency: "BRL", income: "5000.00", expense: "2500.00" }],
    categories: [],
  },
});
const money = (value: string) => `R$ ${value}`;

it("conta o mês em frases, contra a média", () => {
  expect(longChange(full)).toEqual({ change: "500.10", months: 3 });
  expect(reportSentences(full, false, money)).toEqual([
    "O patrimônio fechou o mês com R$ 499.90 a menos e R$ 500.10 a mais do que 3 meses antes.",
    "Os proventos somaram R$ 50.00, R$ 30.00 a mais do que a média dos 3 meses anteriores.",
    "Entrou R$ 5000.00 e saiu R$ 2500.00: sobrou R$ 2500.00 (50,0% do que entrou).",
    "Os gastos foram R$ 500.00 a menos do que a média dos 3 meses anteriores.",
  ]);
});

it("no mês em curso não compara; sem Finanças não fala de gasto", () => {
  expect(reportSentences({ ...full, finance: null }, true, money)).toEqual([
    "Os proventos somaram R$ 50.00.",
  ]);
});

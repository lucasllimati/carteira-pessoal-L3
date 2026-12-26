import { describe, expect, it } from "vitest";

import type { Recurring } from "./api";
import { billsIn, coveredBills, fixedCosts, monthlyBills } from "./fixed-costs";

const recurring = (id: string, amount: string, more: Partial<Recurring> = {}): Recurring => ({
  id,
  description: id,
  account_id: "conta",
  category_id: null,
  amount,
  day: 5,
  every_months: 1,
  start: "2025-01",
  end: null,
  ...more,
});
const ACCOUNTS = [
  { id: "conta", currency: "BRL" as const },
  { id: "fora", currency: "USD" as const },
];
const ITEMS = [
  recurring("Internet", "-100.00"),
  recurring("Aluguel", "-1500.00", { start: "2026-03" }),
  recurring("IPTU", "-1200.00", { every_months: 12, start: "2025-02" }),
  recurring("Academia", "-90.00", { end: "2026-01" }),
  recurring("Salário", "5000.00"),
  recurring("Hosting", "-10.00", { account_id: "fora" }),
];
const flow = (month: string, income: string, expense: string) => ({
  month,
  currency: "BRL" as const,
  income,
  expense,
  net: "0.00",
});

describe("billsIn", () => {
  it("traz só os gastos em reais que caem no mês, do maior para o menor", () => {
    const names = (month: string) => billsIn(ITEMS, ACCOUNTS, month).map((b) => b.name);
    expect(names("2026-02")).toEqual(["IPTU", "Internet"]);
    expect(names("2026-04")).toEqual(["Aluguel", "Internet"]);
    expect(names("2026-01")).toEqual(["Internet", "Academia"]);
  });
});

describe("fixedCosts", () => {
  const input = {
    recurring: ITEMS,
    accounts: ACCOUNTS,
    month: "2026-04",
    current: "2026-05",
    trend: [flow("2026-04", "5000.00", "2500.00")],
    closed: [flow("2026-02", "0.00", "0.00"), flow("2026-03", "4000.00", "1.00")],
  };

  it("mostra o fixo, a parte da renda, o ano anterior e o variável", () => {
    expect(fixedCosts(input)).toMatchObject({
      fixed: "1600.00",
      shareOfIncome: "40.0",
      yearAgo: "190.00",
      variable: "900.00",
    });
  });

  it("não inventa o variável com o mês em curso ou com gasto faltando", () => {
    expect(fixedCosts({ ...input, current: "2026-04" }).variable).toBeNull();
    expect(
      fixedCosts({ ...input, trend: [flow("2026-04", "0.00", "10.00")], closed: [] }),
    ).toMatchObject({ variable: null, shareOfIncome: null });
  });
});

describe("coveredBills", () => {
  it("paga da mais barata para a mais cara e diz quanto falta", () => {
    const bills = monthlyBills(ITEMS, ACCOUNTS, "2026-04");
    expect(bills.find((b) => b.name === "IPTU")?.amount).toBe("100.00");
    expect(coveredBills(bills, "250.00").map((b) => [b.name, b.state, b.missing])).toEqual([
      ["Internet", "paid", "0.00"],
      ["IPTU", "paid", "0.00"],
      ["Aluguel", "part", "1450.00"],
    ]);
    expect(coveredBills(bills, "0.00").every((b) => b.state === "open")).toBe(true);
  });
});

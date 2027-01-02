import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type * as api from "@/lib/api";
import { currentMonth, shiftMonth } from "@/lib/finance";

import { MonthNumbers } from "./finance-month";

function summaryOf(month: string) {
  return {
    month,
    accounts: [{ id: "1", kind: "checking", currency: "BRL", balance: "100.00", archived: false }],
    trend: [{ month, currency: "BRL", income: "5000.00", expense: "1000.00" }],
  } as unknown as api.FinanceSummary;
}

const html = (month: string) =>
  renderToStaticMarkup(<MonthNumbers summary={summaryOf(month)} hidden={false} />);

describe("MonthNumbers", () => {
  it("gives the savings rate of a closed month", () => {
    expect(html(shiftMonth(currentMonth(), -1))).toMatch(/guardou 80(,0)?%/);
  });

  it("gives no savings rate while the month is running", () => {
    const page = html(currentMonth());

    expect(page).toContain("Sobrou até hoje");
    expect(page).toMatch(/entrou .* saiu/);
    expect(page).not.toContain("guardou");
  });

  it("shows the last closed month while the current one has no entry yet", () => {
    const [now, before] = [currentMonth(), shiftMonth(currentMonth(), -1)];
    const trend = [
      { month: before, currency: "BRL", income: "5000.00", expense: "1000.00" },
      { month: now, currency: "BRL", income: "0.00", expense: "0.00" },
    ];
    const summary = { ...summaryOf(now), trend } as unknown as api.FinanceSummary;

    const page = renderToStaticMarkup(<MonthNumbers summary={summary} hidden={false} />);

    expect(page).not.toContain("Sobrou até hoje");
    expect(page).toMatch(/guardou 80(,0)?%.*este mês ainda não tem lançamento/);
  });
});

import { describe, expect, it } from "vitest";

import type { FinanceMonthFlow } from "./finance";
import {
  closedQuarter,
  compound,
  quarterMoney,
  quarterMonths,
  quarterReturn,
  shiftQuarter,
  quarterIncome,
} from "./quarter";

const flow = (month: string, income: string, expense: string, currency = "BRL") =>
  ({ month, income, expense, currency }) as FinanceMonthFlow;

describe("revisão do trimestre", () => {
  it("abre no último trimestre fechado", () => {
    expect(closedQuarter("2026-12").months).toEqual(["2026-07", "2026-08", "2026-09"]);
    expect(closedQuarter("2027-01")).toEqual({
      key: "2026-T4",
      label: "4º trimestre de 2026",
      months: ["2026-10", "2026-11", "2026-12"],
    });
    expect(shiftQuarter(closedQuarter("2027-01"), -4).key).toBe("2025-T4");
  });

  it("junta os meses um sobre o outro, sem somar", () => {
    expect(compound(["1.00", "1.00"])).toBe("2.01");
    expect(compound(["10.00", "-10.00"])).toBe("-1.00");
    expect(compound([])).toBe("0.00");
  });

  it("a rentabilidade usa só os meses do trimestre, e o CDI só quando está completo", () => {
    const quarter = closedQuarter("2026-12");
    const row = (month: string, portfolio: string, cdi: string | null) => ({
      month,
      portfolio,
      cdi,
    });

    expect(
      quarterReturn([row("2026-06", "50.00", "1.00"), row("2026-08", "2.00", "1.00")], quarter),
    ).toEqual({ portfolio: "2.00", cdi: "1.00", months: 1 });
    expect(quarterReturn([row("2026-08", "2.00", null)], quarter)?.cdi).toBeNull();
    expect(quarterReturn([], quarter)).toBeNull();
  });

  it("soma o que entrou e saiu em reais", () => {
    const quarter = closedQuarter("2026-12");
    const trend = [
      flow("2026-06", "999.00", "0.00"),
      flow("2026-07", "100.00", "60.00"),
      flow("2026-09", "100.00", "160.00"),
      flow("2026-09", "5.00", "0.00", "USD"),
    ];

    expect(quarterMoney(trend, quarter)).toEqual({
      income: "200.00",
      expense: "220.00",
      leftover: "-20.00",
    });
    expect(quarterMoney([flow("2026-07", "0.00", "0.00")], quarter)).toBeNull();
  });

  it("mês a mês, em ordem, com o mês sem movimento zerado", () => {
    const trend = [
      flow("2026-09", "100.00", "160.00"),
      flow("2026-09", "5.00", "0.00", "USD"),
      flow("2026-07", "100.00", "60.00"),
    ];
    expect(quarterMonths(trend, closedQuarter("2026-12"))).toEqual([
      { month: "2026-07", income: "100.00", expense: "60.00", leftover: "40.00" },
      { month: "2026-08", income: "0.00", expense: "0.00", leftover: "0.00" },
      { month: "2026-09", income: "100.00", expense: "160.00", leftover: "-60.00" },
    ]);
  });
});

it("soma só os proventos em reais já recebidos no trimestre", () => {
  const quarter = closedQuarter("2026-12");
  const paid = (pay_date: string, amount: string, currency = "BRL") => ({
    pay_date,
    amount,
    currency,
  });
  const events = [
    paid("2026-07-01", "10.00"),
    paid("2026-09-30", "5.50"),
    paid("2026-10-01", "99.00"),
    paid("2026-08-10", "99.00", "USD"),
  ];
  expect(quarterIncome(events, quarter, "2026-12-01")).toBe("15.50");
  expect(quarterIncome(events, quarter, "2026-09-01")).toBe("10.00");
});

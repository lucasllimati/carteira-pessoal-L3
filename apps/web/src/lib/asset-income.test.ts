import { describe, expect, it } from "vitest";

import type { IncomeAnnounced, IncomeEventItem } from "./api";
import { assetIncome } from "./asset-income";

const base: IncomeEventItem = {
  id: "e1",
  pay_date: "2026-01-15",
  ex_date: null,
  ticker: "ITSA4",
  kind: "dividendo",
  amount: "10.00",
  quantity: "100",
  currency: "BRL",
  source: "import",
  gross_amount: null,
  per_share: null,
  per_unit: null,
  reimbursement: false,
  import_file_name: null,
  created_at: "2026-01-15T12:00:00Z",
  edited_at: null,
};
const event = (over: Partial<IncomeEventItem>): IncomeEventItem => ({ ...base, ...over });

describe("proventos do ativo", () => {
  const events = [
    event({ id: "a", pay_date: "2025-11-03", kind: "jcp", amount: "3.40" }),
    event({ id: "b", pay_date: "2026-01-15", amount: "10.00" }),
    event({ id: "c", pay_date: "2026-01-30", kind: "jcp", amount: "2.55" }),
    event({ id: "d", pay_date: "2026-03-01", amount: "1.00", source: "auto" }),
    event({ id: "x", ticker: "WEGE3", amount: "99.00" }),
  ];

  it("soma mês a mês por tipo e preenche os meses vazios", () => {
    const result = assetIncome(events, [], "ITSA4", "2026-02-10");
    expect(result.months.map((m) => [m.month, m.total])).toEqual([
      ["2025-11", "3.40"],
      ["2025-12", "0.00"],
      ["2026-01", "12.55"],
    ]);
    expect(result.months[2].byKind).toMatchObject({ dividendo: "10.00", jcp: "2.55" });
    expect(result.kinds).toEqual(["dividendo", "jcp"]);
    expect(result.total).toBe("15.95");
  });

  it("totaliza cada ano, do mais novo ao mais antigo", () => {
    const result = assetIncome(events, [], "ITSA4", "2026-02-10");
    expect(result.years.map((y) => [y.year, y.total])).toEqual([
      ["2026", "12.55"],
      ["2025", "3.40"],
    ]);
    expect(result.years[0].byKind.jcp).toBe("2.55");
  });

  it("separa o que ainda vai cair e não repete o anúncio que já virou estimativa", () => {
    const announced: IncomeAnnounced[] = [
      {
        ticker: "ITSA4",
        kind: "dividendo",
        com_date: "2026-02-20",
        pay_date: "2026-03-01",
        rate: "0.01",
        quantity: "100",
        amount: "1.00",
      },
      {
        ticker: "ITSA4",
        kind: "jcp",
        com_date: "2026-02-20",
        pay_date: "2026-04-01",
        rate: "0.02",
        quantity: "100",
        amount: "2.00",
      },
      { ...announcedOther() },
    ];
    const result = assetIncome(events, announced, "ITSA4", "2026-02-10");
    expect(result.upcoming.map((e) => e.id)).toEqual(["d"]);
    expect(result.announced.map((a) => a.pay_date)).toEqual(["2026-04-01"]);
  });

  it("sem proventos, tudo vazio", () => {
    const result = assetIncome([], [], "ITSA4", "2026-02-10");
    expect(result.months).toEqual([]);
    expect(result.years).toEqual([]);
    expect(result.total).toBe("0.00");
  });

  it("soma o rendimento dos recibos ligados ao ativo principal", () => {
    const fii = [
      event({
        id: "m",
        ticker: "HGLG11",
        kind: "rendimento",
        amount: "16.50",
        pay_date: "2023-07-14",
      }),
      event({
        id: "r",
        ticker: "HGLG13",
        kind: "rendimento",
        amount: "4.56",
        pay_date: "2023-07-14",
      }),
      event({
        id: "o",
        ticker: "HGLG14",
        kind: "rendimento",
        amount: "5.40",
        pay_date: "2023-07-14",
      }),
    ];
    expect(assetIncome(fii, [], "HGLG11", "2026-02-10").total).toBe("16.50");
    expect(assetIncome(fii, [], "HGLG11", "2026-02-10", ["HGLG13", "HGLG14"]).total).toBe("26.46");
  });
});

function announcedOther(): IncomeAnnounced {
  return {
    ticker: "WEGE3",
    kind: "jcp",
    com_date: "2026-02-20",
    pay_date: "2026-04-01",
    rate: "0.02",
    quantity: "100",
    amount: "2.00",
  };
}

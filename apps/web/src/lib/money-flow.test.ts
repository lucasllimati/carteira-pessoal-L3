import { describe, expect, it } from "vitest";

import { moneyFlow, yearSoFar } from "./money-flow";

const category = (key: string, total: string) => ({ key, label: key, total });

describe("moneyFlow", () => {
  it("fecha com o que entrou: gastos, investido e o que ficou", () => {
    const flow = moneyFlow({
      income: "1000.00",
      expense: "600.00",
      categories: [
        category("a", "50.00"),
        category("b", "300.00"),
        category("c", "100.00"),
        category("d", "80.00"),
        category("e", "40.00"),
        category("none", "30.00"),
      ],
      invested: "250.00",
    });
    expect(flow.spent.map((p) => [p.key, p.total])).toEqual([
      ["b", "300.00"],
      ["c", "100.00"],
      ["d", "80.00"],
      ["a", "50.00"],
      ["rest", "70.00"],
    ]);
    expect(flow.spent[0].share).toBe("30.0");
    expect(flow.invested?.total).toBe("250.00");
    expect([flow.kept.label, flow.kept.total]).toEqual(["Ficou na conta", "150.00"]);
  });

  it("sem nenhuma categoria, o total é só Gastos", () => {
    const flow = moneyFlow({
      income: "100.00",
      expense: "90.00",
      categories: [category("none", "90.00")],
      invested: null,
    });
    expect(flow.spent.map((p) => [p.label, p.total])).toEqual([["Gastos", "90.00"]]);
  });

  it("diz quando o aporte saiu do que já existia e ignora resgate", () => {
    const base = { income: "100.00", expense: "90.00", categories: [] };
    expect(moneyFlow({ ...base, invested: "50.00" }).kept).toMatchObject({
      label: "Veio do que você já tinha",
      total: "-40.00",
    });
    expect(moneyFlow({ ...base, invested: "-50.00" }).invested).toBeNull();
    expect(moneyFlow({ ...base, income: "0.00", invested: null }).kept.share).toBeNull();
  });
});

describe("yearSoFar", () => {
  it("soma só os meses do ano até o escolhido, em reais", () => {
    const flow = (month: string, currency: "BRL" | "USD" = "BRL") => ({
      month,
      currency,
      income: "100.00",
      expense: "40.00",
      net: "60.00",
    });
    const { months, flow: year } = yearSoFar({
      month: "2026-02",
      flows: [flow("2025-12"), flow("2026-01"), flow("2026-02"), flow("2026-02", "USD")],
      history: {
        months: ["2025-12", "2026-01", "2026-02"],
        rows: [
          {
            category_id: "m",
            values: ["9.00", "10.00", "20.00"],
            total: "39.00",
            average: "13.00",
          },
        ],
      },
      contribution: [
        { month: "2025-12", done: "7.00" },
        { month: "2026-01", done: "5.00" },
      ],
      name: () => "Mercado",
    });
    expect(months).toBe(2);
    expect(year).toEqual({
      income: "200.00",
      expense: "80.00",
      categories: [{ key: "m", label: "Mercado", total: "30.00" }],
      invested: "5.00",
    });
  });
});

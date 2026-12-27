import { describe, expect, it } from "vitest";

import type { BudgetLine, FinanceInsights, Subcategory } from "./api";
import { budgetMoves, needSplit, paceReading, shareOf, subSpending } from "./insights-month";

const day = (number: number, spent: string | null, normal: string | null) => ({
  day: `2026-12-0${number}`,
  spent,
  normal,
});
const pace = (...days: FinanceInsights["pace"]["days"]) => ({ months: 3, days });

it("compara o último dia conhecido com o normal do mesmo dia", () => {
  expect(
    paceReading(pace(day(1, "10.00", "5.00"), day(2, "30.00", "50.00"), day(3, null, "60.00"))),
  ).toEqual({
    day: "2026-12-02",
    spent: "30.00",
    normal: "50.00",
    gap: "20.00",
    side: "less",
  });
  expect(paceReading(pace(day(1, "9.00", "5.00")))?.side).toBe("more");
  expect(paceReading(pace(day(1, "5.00", "5.00")))?.side).toBe("same");
  expect(paceReading(pace(day(1, "5.00", null)))?.normal).toBeNull();
  expect(paceReading(pace(day(1, null, "5.00")))).toBeNull();
});

it("separa o essencial da escolha", () => {
  const split = needSplit([
    { nature: "essential", total: "600.00" },
    { nature: "fees", total: "50.00" },
    { nature: "lifestyle", total: "250.00" },
    { nature: null, total: "100.00" },
  ]);
  expect(split).toEqual({
    needed: "650.00",
    chosen: "250.00",
    unknown: "100.00",
    total: "1000.00",
  });
  expect(shareOf(split.needed, split.total)).toBe("65");
});

it("subcategorias dentro da categoria, da maior para a menor", () => {
  const row = (category_id: string, subcategory_id: string, total: string) => ({
    category_id,
    subcategory_id,
    total,
  });
  const names = [
    { id: "luz", name: "Luz" },
    { id: "agua", name: "Água" },
  ] as Subcategory[];
  const parts = subSpending(
    [row("casa", "agua", "9.00"), row("casa", "luz", "100.00"), row("casa", "sumiu", "1.00")],
    names,
  );
  expect(parts.get("casa")?.map((p) => p.name)).toEqual(["Luz", "Água"]);
});

describe("remanejar", () => {
  const line = (category_id: string, budget: string, remaining: string, status: string) =>
    ({ category_id, budget, remaining, status, spent: "0.00" }) as BudgetLine;

  it("tira de quem tem mais livre, sem zerar o orçamento de lá", () => {
    expect(
      budgetMoves([
        line("mercado", "500.00", "-80.00", "over"),
        line("lazer", "300.00", "200.00", "ok"),
        line("pets", "50.00", "50.00", "ok"),
        line("viagem", "900.00", "100.00", "warn"),
      ]),
    ).toEqual([{ from: "lazer", to: "mercado", amount: "80.00" }]);
    expect(
      budgetMoves([line("a", "10.00", "-80.00", "over"), line("b", "50.00", "50.00", "ok")]),
    ).toEqual([{ from: "b", to: "a", amount: "49.99" }]);
  });

  it("não promete o mesmo dinheiro duas vezes", () => {
    expect(
      budgetMoves([
        line("a", "10.00", "-70.00", "over"),
        line("b", "10.00", "-60.00", "over"),
        line("c", "300.00", "100.00", "ok"),
      ]),
    ).toEqual([
      { from: "c", to: "a", amount: "70.00" },
      { from: "c", to: "b", amount: "30.00" },
    ]);
    expect(budgetMoves([line("a", "10.00", "-5.00", "over")])).toEqual([]);
  });
});

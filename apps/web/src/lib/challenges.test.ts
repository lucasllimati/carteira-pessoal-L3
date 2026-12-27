import { describe, expect, it } from "vitest";

import type { BudgetLine, SpendingHistory } from "./api";
import {
  challengeLimit,
  challengeOptions,
  daysLeft,
  monthChallenges,
  usualSpending,
} from "./challenges";

const history = (values: Record<string, string[]>): SpendingHistory => ({
  months: ["2026-08", "2026-09", "2026-10", "2026-11", "2026-12"],
  rows: Object.entries(values).map(([id, v]) => ({
    category_id: id === "none" ? null : id,
    values: v,
    total: "0.00",
    average: "0.00",
  })),
});
const line = (id: string, budget: string | null, spent: string, monthOnly = true): BudgetLine => ({
  category_id: id,
  budget,
  spent,
  remaining: null,
  pct_used: null,
  status: "ok",
  month_only: monthOnly,
  carried: "0.00",
  carries: false,
});

describe("usualSpending", () => {
  it("é a média dos 3 meses antes, sem o mês escolhido e sem os mais antigos", () => {
    const usual = usualSpending(
      history({
        food: ["900.00", "300.00", "200.00", "100.00", "999.00"],
        none: ["1.00", "1.00", "1.00", "1.00", "1.00"],
      }),
      "2026-12",
    );

    expect([...usual]).toEqual([["food", "200.00"]]);
  });

  it("mês sem nenhum gasto não puxa a média, e sem histórico não há costume", () => {
    const rows = { food: ["0.00", "0.00", "0.00", "100.00", "0.00"] };

    expect(usualSpending(history(rows), "2026-12").get("food")).toBe("100.00");
    expect(usualSpending(history(rows), "2026-11").size).toBe(0);
  });
});

describe("monthChallenges", () => {
  const usual = new Map([["food", "200.00"]]);

  it("é o valor só deste mês abaixo do costume", () => {
    expect(monthChallenges([line("food", "160.00", "100.00")], usual)).toEqual([
      {
        categoryId: "food",
        limit: "160.00",
        spent: "100.00",
        usual: "200.00",
        cut: "20",
        left: "60.00",
        over: null,
      },
    ]);
  });

  it("não conta o orçamento de todo mês, o valor maior que o costume nem categoria sem costume", () => {
    expect(
      monthChallenges(
        [
          line("food", "160.00", "0.00", false),
          line("food", "200.00", "0.00"),
          line("gift", "50.00", "0.00"),
        ],
        usual,
      ),
    ).toEqual([]);
  });

  it("no limite exato ainda cumpre; um centavo a mais passa", () => {
    expect(monthChallenges([line("food", "160.00", "160.00")], usual)[0].over).toBeNull();
    const [over] = monthChallenges([line("food", "160.00", "160.01")], usual);
    expect([over.over, over.left]).toEqual(["0.01", "0.00"]);
  });
});

it("oferece as que mais gastam primeiro, menos as que já têm um valor só do mês", () => {
  const usual = new Map([
    ["food", "200.00"],
    ["fun", "500.00"],
    ["gift", "900.00"],
  ]);
  const lines = [line("gift", "50.00", "0.00"), line("food", "180.00", "0.00", false)];

  expect(challengeOptions(lines, usual)).toEqual([
    { categoryId: "fun", usual: "500.00", budget: null },
    { categoryId: "food", usual: "200.00", budget: "180.00" },
  ]);
});

it("calcula o limite e os dias que faltam", () => {
  expect(challengeLimit("200.00", 20)).toBe("160.00");
  expect(challengeLimit("99.99", 10)).toBe("89.99");
  expect(daysLeft("2026-12-25")).toBe(7);
  expect(daysLeft("2028-02-29")).toBe(1);
});

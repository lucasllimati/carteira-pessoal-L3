import { describe, expect, it } from "vitest";

import { addMonths, calendarItems, followedItems, monthWeeks } from "./income-calendar";

describe("monthWeeks", () => {
  it("vai de domingo a sábado, com branco fora do mês", () => {
    const weeks = monthWeeks("2026-12"); // começa numa terça
    expect(weeks[0]).toEqual([null, null, ...[1, 2, 3, 4, 5].map((d) => `2026-12-0${d}`)]);
    expect(weeks.flat().filter(Boolean)).toHaveLength(31);
    expect(weeks.every((week) => week.length === 7)).toBe(true);
    expect(monthWeeks("2028-02").flat().filter(Boolean)).toHaveLength(29);
  });
});

it("addMonths passa de um ano para o outro", () => {
  expect(addMonths("2026-12", 1)).toBe("2027-01");
  expect(addMonths("2026-01", -1)).toBe("2025-12");
});

it("um anúncio vira dois dias: a data com e o pagamento", () => {
  const items = calendarItems(
    [],
    [
      {
        ticker: "ITSA4",
        kind: "jcp",
        com_date: "2026-12-28",
        pay_date: "2027-01-15",
        rate: "0.10",
        quantity: "100",
        amount: "8.50",
      },
    ],
  );
  expect(items.map((i) => [i.day, i.what])).toEqual([
    ["2026-12-28", "com"],
    ["2027-01-15", "pay"],
  ]);
});

it("o acompanhado entra pela data-ex, com o valor por cota", () => {
  const [item] = followedItems([
    {
      ticker: "VOO",
      currency: "USD",
      dividends: [{ ex_date: "2026-12-21", per_share: "1.80" }],
      splits: [],
      years: [],
      last_12_months: "7.00",
    },
  ]);
  expect(item).toMatchObject({ what: "ex", amount: "1.80", followed: true });
});

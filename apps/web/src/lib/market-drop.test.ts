import { expect, it } from "vitest";

import { type DropInput, marketDrop } from "./market-drop";

const INPUT: DropInput = {
  brl: { total: "10000.00", outside: "4000.00" },
  usd: { total: "1000.00", outside: "0.00" },
  rate: "5.00",
  drop: "30",
  dollar: "0",
};

it("a queda vale só para o que está na bolsa", () => {
  // 4.000 + 6.000 × 0,7 + US$ 700 × 5 = 11.700 de 15.000.
  expect(marketDrop(INPUT)).toEqual({
    before: "15000.00",
    after: "11700.00",
    lost: "3300.00",
    lostPct: "22.0",
    toRecover: "28.2",
  });
});

it("o dólar mais caro segura parte da queda, e mais barato piora", () => {
  expect(marketDrop({ ...INPUT, dollar: "20" })?.after).toBe("12400.00");
  expect(marketDrop({ ...INPUT, dollar: "-10" })?.after).toBe("11350.00");
});

it("sem cotação, só calcula quem não tem dólar; número fora da faixa não calcula", () => {
  expect(marketDrop({ ...INPUT, rate: null })).toBeNull();
  const onlyBrl = { ...INPUT, usd: { total: "0.00", outside: "0.00" }, rate: null };
  expect(marketDrop(onlyBrl)?.after).toBe("8200.00");
  expect(marketDrop({ ...INPUT, drop: "101" })).toBeNull();
  expect(marketDrop({ ...INPUT, dollar: "abc" })).toBeNull();
});

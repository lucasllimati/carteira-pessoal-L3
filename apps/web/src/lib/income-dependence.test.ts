import { expect, it } from "vitest";

import { incomeDependence } from "./income-dependence";

const payer = (ticker: string, last_12_months: string) => ({ ticker, last_12_months });

it("diz quanto vem dos maiores e o que sobra sem o primeiro", () => {
  const found = incomeDependence([
    payer("B", "300.00"),
    payer("A", "600.00"),
    payer("C", "200.00"),
    payer("D", "100.00"),
    payer("Z", "0.00"),
  ]);
  expect(found).toMatchObject({
    payers: 4,
    half: 1,
    topThreePct: "91.7",
    perMonth: "100.00",
    withoutTop: "50.00",
  });
  expect(found?.top[0]).toEqual({ ticker: "A", amount: "600.00", pct: "50.0" });
});

it("um pagador só não tem comparação", () => {
  expect(incomeDependence([payer("A", "10.00"), payer("B", "0.00")])).toBeNull();
});

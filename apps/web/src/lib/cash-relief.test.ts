import { expect, it } from "vitest";

import { cashRelief } from "./cash-relief";

const part = (due: string, principal: string, interest: string) => ({
  number: 1,
  due,
  payment: (Number(principal) + Number(interest)).toFixed(2),
  principal,
  interest,
  balance: "0.00",
});

it("soma cartão e dívida por mês e diz quando cada uma libera dinheiro", () => {
  const found = cashRelief(
    [
      { month: "2026-12", installments: "300.00" },
      { month: "2027-01", installments: "300.00" },
      { month: "2027-02", installments: "100.00" },
    ],
    [
      {
        name: "Moto",
        installments: [part("2026-12-10", "90.00", "10.00"), part("2027-01-10", "95.00", "5.00")],
      },
    ],
  );
  expect(found.months.map((m) => m.total)).toEqual(["400.00", "400.00", "100.00"]);
  expect(found.months[0]).toMatchObject({ principal: "90.00", interest: "10.00" });
  expect(found.reliefs).toEqual([
    { month: "2027-02", name: "Parcelas do cartão", amount: "200.00" },
    { month: "2027-02", name: "Moto", amount: "100.00" },
  ]);
});

it("dívida que acaba depois do período não é prometida", () => {
  const months = [{ month: "2026-12", installments: "0.00" }];
  const loans = [{ name: "Casa", installments: [part("2040-01-10", "90.00", "10.00")] }];
  expect(cashRelief(months, loans).reliefs).toEqual([]);
});

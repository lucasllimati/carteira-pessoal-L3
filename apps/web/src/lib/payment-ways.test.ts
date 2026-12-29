import { expect, it } from "vitest";

import type { FinanceAccount } from "./api";
import { savedOf, waysOf } from "./payment-ways";

const account = (id: string, name: string, institution: string) =>
  ({ id, name, institution }) as FinanceAccount;

it("junta por forma, do maior para o menor, com cada cartão dentro", () => {
  const found = waysOf(
    {
      saved: [],
      spent: [
        {
          way: "pix",
          account_id: "a",
          total: "50.00",
          installments: "0.00",
          count: 1,
          entries: [],
        },
        {
          way: "card",
          account_id: "b",
          total: "30.00",
          installments: "10.00",
          count: 2,
          entries: [],
        },
        {
          way: "card",
          account_id: "c",
          total: "70.00",
          installments: "0.00",
          count: 3,
          entries: [],
        },
      ],
    },
    [account("b", "Azul", "inter"), account("c", "Roxo", "nubank")],
  );
  expect(found.total).toBe("150.00");
  expect(found.groups.map((g) => [g.label, g.total])).toEqual([
    ["Cartão de crédito", "100.00"],
    ["Pix", "50.00"],
  ]);
  expect(found.groups[0].accounts.map((a) => [a.name, a.atOnce, a.installments])).toEqual([
    ["Roxo", "70.00", "0.00"],
    ["Azul", "20.00", "10.00"],
  ]);
  expect(found.groups[1].accounts[0].name).toBe("Conta apagada");
});

it("o investido soma por categoria, com o que voltou à parte", () => {
  const row = { category_id: "x", saved: "10.00", returned: "3.00" };
  const spent = {
    spent: [],
    saved: [
      { ...row, account_id: "a" },
      { ...row, account_id: "b" },
    ],
  };
  expect(savedOf(spent, [{ id: "x", name: "Investimentos" }])).toEqual({
    saved: "20.00",
    returned: "6.00",
    groups: [{ id: "x", name: "Investimentos", saved: "20.00", returned: "6.00" }],
  });
});

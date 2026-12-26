import { expect, it } from "vitest";

import type { FinanceAccount, Holding, Position } from "./api";
import { accountPlaces, holdingPlaces, positionPlaces } from "./family-sheet";

const position = (ticker: string, broker_split?: Position["broker_split"]) =>
  ({
    ticker,
    broker_split,
    asset_class: "acoes",
    currency: "BRL",
    market_value: "100.00",
    total_cost: "80.00",
  }) as Position;

it("junta por corretora, divide o ativo que está em duas e deixa o sem lugar no fim", () => {
  const places = positionPlaces(
    [
      position("VALE3"),
      position("ITSA4", [
        { broker: "XP", pct: "60.00" },
        { broker: "Clear", pct: "40.00" },
      ]),
      position("BBAS3", [{ broker: "XP", pct: "100.00" }]),
    ],
    false,
  );
  expect(places.map((p) => [p.place, p.rows.map((r) => r.name)])).toEqual([
    ["Clear", ["ITSA4"]],
    ["XP", ["ITSA4", "BBAS3"]],
    ["Não informado", ["VALE3"]],
  ]);
  expect(places[0].rows[0].detail).toBe("Ações, 40,00% do total");
});

it("deixa de fora conta arquivada e investimento encerrado, e respeita valores ocultos", () => {
  const account = {
    name: "Conta",
    institution: "itau",
    kind: "checking",
    currency: "BRL",
    balance: "10.00",
    last4: "1234",
  } as FinanceAccount;
  const accounts = accountPlaces([account, { ...account, archived: true }], true);
  expect(accounts).toHaveLength(1);
  expect(accounts[0].rows).toHaveLength(1);
  expect(accounts[0].rows[0].detail).toBe("Conta corrente, final 1234");
  expect(accounts[0].rows[0].value).not.toContain("10,00");
  expect(holdingPlaces([{ closed: true } as Holding], false)).toEqual([]);
});

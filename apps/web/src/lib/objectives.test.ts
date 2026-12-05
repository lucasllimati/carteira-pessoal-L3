import { describe, expect, it } from "vitest";

import type { Objective } from "./api";
import { objectiveView, sharedAccounts } from "./objectives";

const objective = (extra: Partial<Objective> = {}): Objective => ({
  id: "o1",
  name: "Viagem",
  target: "8000.00",
  saved: "2000.00",
  target_month: "2027-06",
  account_id: null,
  ...extra,
});
const accounts = [{ id: "a1", name: "Caixinha", balance: "5000.00" }];

describe("objectiveView", () => {
  it("usa o valor guardado e diz quanto falta por mês até o prazo", () => {
    const view = objectiveView(objective(), accounts, "2026-12-05");

    expect([view.current, view.missing, view.months, view.perMonth]).toEqual([
      "2000.00",
      "6000.00",
      6,
      "1000.00",
    ]);
    expect(view.account).toBeNull();
  });

  it("com conta ligada, vale o saldo dela", () => {
    const view = objectiveView(objective({ account_id: "a1" }), accounts, "2026-12-05");

    expect([view.current, view.account]).toEqual(["5000.00", "Caixinha"]);
  });

  it("conta ligada ainda não carregada não inventa progresso", () => {
    const view = objectiveView(objective({ account_id: "zz" }), accounts, "2026-12-05");

    expect(view.unknown).toBe(true);
  });
});

describe("sharedAccounts", () => {
  it("aponta a conta usada por mais de um objetivo", () => {
    const list = [
      objective({ id: "1", account_id: "a1" }),
      objective({ id: "2", account_id: "a1" }),
      objective({ id: "3", account_id: "a2" }),
      objective({ id: "4" }),
      objective({ id: "5" }),
    ];

    expect([...sharedAccounts(list)]).toEqual(["a1"]);
  });
});

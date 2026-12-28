import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Receivable } from "./api";
import { debtors, payable, settlement } from "./settlement";

const item = (id: string, amount: string, more: Partial<Receivable> = {}): Receivable =>
  ({
    id,
    who: "Bia",
    amount,
    currency: "BRL",
    monthly: false,
    since: "2026-11-10",
    expense: null,
    ...more,
  }) as Receivable;
const parcel = (number: number, total: number, own_share = "0.00") =>
  ({
    id: "x",
    amount: "-90.00",
    own_share,
    installment: { number, total },
  }) as unknown as FinanceTransaction;
const set = (...keys: string[]) => new Set(keys);

describe("acerto com a pessoa", () => {
  it("paga na ordem e mostra o que sobra", () => {
    const found = settlement(
      [item("a", "200.00"), item("b", "180.00")],
      set("a", "b"),
      set(),
      "500.00",
    );
    expect([found.wanted, found.used, found.left, found.missing]).toEqual([
      "380.00",
      "380.00",
      "120.00",
      "0.00",
    ]);
  });

  it("quando não chega, o último recebe uma parte e o resto não vai", () => {
    const list = [item("a", "100.00"), item("b", "100.00"), item("c", "10.00")];
    const found = settlement(list, set("a", "b", "c"), set(), "150.00");
    expect(found.items.map((i) => [i.receivable_id, i.amount])).toEqual([
      ["a", "100.00"],
      ["b", "50.00"],
    ]);
    expect(found.missing).toBe("60.00");
  });

  it("a compra toda soma as parcelas que faltam, depois do que já venceu", () => {
    const list = [item("a", "90.00", { expense: parcel(1, 3) }), item("b", "50.00")];
    const found = settlement(list, set("a", "b"), set("a"), "300.00");
    expect(found.lines).toEqual([
      { key: "a", pays: "90.00", ahead: "160.00" },
      { key: "b", pays: "50.00", ahead: "0.00" },
    ]);
    expect([found.wanted, found.missing]).toEqual(["320.00", "20.00"]);
    expect(found.items[0].whole).toBe(true);
  });

  it("na última parcela não há compra toda, e a minha parte não entra", () => {
    const last = item("a", "90.00", { expense: parcel(3, 3) });
    expect(settlement([last], set("a"), set("a"), "90.00").items[0].whole).toBe(false);
    const shared = item("a", "60.00", { expense: parcel(1, 2, "30.00") });
    expect(settlement([shared], set("a"), set("a"), "200.00").wanted).toBe("120.00");
  });

  it("fora: outra moeda e o que se repete; os nomes não se repetem", () => {
    const list = [
      item("a", "1.00", { since: "2026-12-01" }),
      item("b", "1.00", { monthly: true }),
      item("c", "1.00", { currency: "USD" }),
      item("d", "1.00", { who: "bia" }),
    ];
    expect(payable(list).map((i) => i.id)).toEqual(["d", "a"]);
    expect(debtors(list)).toHaveLength(1);
  });
});

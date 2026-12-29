import { describe, expect, it } from "vitest";

import type { Entry, FinanceTransaction, Receivable } from "./api";
import { linkBody, linkPlan, owedBy } from "./link-marked";

const tx = (id: string, amount: string, over: Partial<FinanceTransaction> = {}) =>
  ({
    id,
    account_id: "a",
    posted_on: "2026-12-03",
    amount,
    currency: "BRL",
    description: id,
    title: null,
    note: null,
    category_id: null,
    origin: "bank",
    transfer_id: null,
    tags: [],
    reconciled: false,
    reimbursed: "0.00",
    own_share: null,
    subcategory_id: null,
    is_fixed: null,
    parts: [],
    ...over,
  }) as FinanceTransaction;
const pix = tx("pix", "100.00");
const entry = (transaction: FinanceTransaction): Entry => ({
  transaction,
  links: [],
  people: [],
  debts: [],
  payment: null,
  rule: null,
});

describe("ligar os marcados", () => {
  it("parte do lado que tem um só", () => {
    const plan = linkPlan([tx("x", "-60.00"), pix, tx("y", "-70.00")]);
    expect(plan).toMatchObject({ anchor: { id: "pix" }, transfer: false });
    const back = linkPlan([tx("x", "-60.00"), pix, tx("z", "5.00")]);
    expect(back).toMatchObject({ anchor: { id: "x" } });
  });

  it("explica o que falta marcar", () => {
    expect(linkPlan([pix])).toMatch(/a entrada e o gasto/);
    expect(linkPlan([pix, tx("z", "5.00"), tx("x", "-1.00"), tx("y", "-1.00")])).toMatch(/um só/);
    expect(linkPlan([pix, tx("x", "-1.00", { transfer_id: "t" })])).toMatch(/Transferência/);
    expect(linkPlan([pix, tx("x", "-1.00", { currency: "USD" })])).toMatch(/mesma moeda/);
  });

  it("mesmo valor em outra conta pode ser transferência", () => {
    expect(linkPlan([pix, tx("x", "-100.00", { account_id: "b" })])).toMatchObject({
      transfer: true,
    });
    expect(linkPlan([pix, tx("x", "-100.00")])).toMatchObject({ transfer: false });
  });

  it("gasta o Pix na ordem e avisa quando acaba", () => {
    const found = linkBody(entry(pix), [tx("x", "-60.00"), tx("y", "-70.00"), tx("z", "-10.00")]);
    if (typeof found === "string") throw new Error(found);
    expect(found.lines.map((line) => line.amount)).toEqual(["60.00", "40.00", "0.00"]);
    expect(found.body.links).toEqual([
      { other_id: "x", amount: "60.00" },
      { other_id: "y", amount: "40.00" },
    ]);
    // Quem deve não é da conta desta janela: fica como está.
    expect(found.body.people).toBeNull();
  });

  it("não repete o que já está ligado", () => {
    const other = tx("x", "-60.00");
    const linked = { ...entry(pix), links: [{ id: "l", other, amount: "60.00" }] };
    expect(linkBody(linked, [other])).toMatch(/já estão ligados/);
  });

  it("só abre o acerto se todos os gastos são de alguém", () => {
    const [x, y] = [tx("x", "-60.00"), tx("y", "-70.00")];
    const owed = (expense: FinanceTransaction) =>
      ({
        id: `r-${expense.id}`,
        expense,
        currency: "BRL",
        monthly: false,
        since: "2026-12-01",
      }) as Receivable;
    const plan = linkPlan([pix, x, y]);
    if (typeof plan === "string") throw new Error(plan);
    expect(owedBy(plan, [owed(x), owed(y)])).toEqual(["r-x", "r-y"]);
    expect(owedBy(plan, [owed(x)])).toBeNull();
  });
});

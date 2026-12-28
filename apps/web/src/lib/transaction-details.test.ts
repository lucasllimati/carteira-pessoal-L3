import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Receivable, Subcategory } from "./api";
import type { FinanceCategory } from "./finance";
import { isFixed, NO_PEOPLE, pathOf, peopleOf, searchText } from "./transaction-details";

const categories = [{ id: "c", name: "Cuidados pessoais" }] as FinanceCategory[];
const subs = [
  { id: "s", category_id: "c", name: "Cabeleireiro", nature: null, is_fixed: true },
] as Subcategory[];
const tx = (over: Partial<FinanceTransaction>) =>
  ({
    id: "x",
    category_id: "c",
    subcategory_id: "s",
    is_fixed: null,
    ...over,
  }) as FinanceTransaction;
const debt = (who: string | null, amount: string, over: Partial<Receivable> = {}) =>
  ({ who, amount, expense: tx({}), income: null, ...over }) as Receivable;

describe("o que a linha conta", () => {
  it("mostra a categoria com a subcategoria, só a categoria ou nada", () => {
    expect(pathOf(tx({}), categories, subs)).toBe("Cuidados pessoais › Cabeleireiro");
    expect(pathOf(tx({ subcategory_id: null }), categories, subs)).toBe("Cuidados pessoais");
    expect(pathOf(tx({ category_id: null }), categories, subs)).toBe("");
  });

  it("o fixo do lançamento vale mais que o da subcategoria", () => {
    expect(isFixed(tx({}), subs)).toBe(true);
    expect(isFixed(tx({ is_fixed: false }), subs)).toBe(false);
    expect(isFixed(tx({ subcategory_id: null }), subs)).toBe(false);
  });

  it("junta quem deve em cada gasto e quem pagou em cada entrada", () => {
    const people = peopleOf({
      open: [debt("Ana", "30.00"), debt(null, "20.00"), debt("Caio", "9.00", { expense: null })],
      received: [debt("Bia", "10.00", { expense: null, income: tx({ id: "pix" }) })],
    });
    expect(people.owes.get("x")).toEqual([
      { who: "Ana", amount: "30.00" },
      { who: null, amount: "20.00" },
    ]);
    expect(people.owes.size).toBe(1);
    expect(people.paid.get("pix")).toBe("Bia");
    expect(searchText(tx({}), subs, people)).toBe("Cabeleireiro Ana");
    expect(searchText(tx({ subcategory_id: null }), subs, NO_PEOPLE)).toBe("");
  });
});

import { describe, expect, it } from "vitest";

import type { EntryPhrase, FinanceAccount, FinanceTransaction } from "./api";
import { newDraft } from "./entry-editor";
import { phraseNotes, withPhrase } from "./entry-phrase";
import type { FinanceCategory } from "./finance";

const accounts = [
  { id: "a", kind: "checking" },
  { id: "c", kind: "credit_card" },
] as FinanceAccount[];
const categories = [
  { id: "m", kind: "expense", neutral: false },
  { id: "s", kind: "income", neutral: false },
  { id: "i", kind: "expense", neutral: true },
] as FinanceCategory[];
const read = (over: Partial<EntryPhrase>): EntryPhrase => ({
  name: "Mercado",
  amount: "1200.50",
  direction: "out",
  posted_on: "2026-12-28",
  account_id: null,
  category_id: "m",
  subcategory_id: "x",
  installments: null,
  paid_with: "pix",
  amount_from_last: false,
  last: null,
  similar: null,
  ...over,
});
const start = newDraft({ account_id: "a", posted_on: "2026-12-29", note: "fica" });
const fill = (over: Partial<EntryPhrase>) => withPhrase(start, read(over), accounts, categories);

describe("a frase no formulário", () => {
  it("preenche o que leu e mantém a conta e o resto", () => {
    expect(fill({})).toMatchObject({
      name: "Mercado",
      amount: "1200,50",
      posted_on: "2026-12-28",
      account_id: "a",
      category_id: "m",
      subcategory_id: "x",
      paid_with: "pix",
      repeat: "once",
      purpose: "mine",
      note: "fica",
    });
  });

  it("no cartão, sem forma de pagamento e com as parcelas", () => {
    expect(fill({ account_id: "c", installments: 3 })).toMatchObject({
      account_id: "c",
      paid_with: "auto",
      repeat: "installments",
      count: "3",
    });
  });

  it("uma conta que não está na lista não entra", () => {
    expect(fill({ account_id: "outra" }).account_id).toBe("a");
  });

  it("a categoria do outro tipo não entra; a de investimento vira dinheiro da própria pessoa", () => {
    expect(fill({ direction: "in" })).toMatchObject({ category_id: "", subcategory_id: "" });
    expect(fill({ direction: "in", category_id: "i" })).toMatchObject({
      category_id: "i",
      purpose: "moved",
    });
    expect(fill({ account_id: "c", category_id: "i" }).category_id).toBe("");
  });

  it("sem valor na frase, não apaga o que já estava", () => {
    const typed = { ...start, amount: "10,00" };
    expect(withPhrase(typed, read({ amount: null }), accounts, categories).amount).toBe("10,00");
  });
});

describe("os avisos da frase", () => {
  const item = {
    description: "PADARIA",
    title: "Padaria",
    amount: "-45.00",
    currency: "BRL",
    posted_on: "2026-12-27",
    account_id: "a",
    category_id: "m",
  } as FinanceTransaction;

  it("diz o que falta, de onde veio e se já existe um parecido", () => {
    const name = () => "Conta azul";
    expect(phraseNotes(read({ amount: null, name: "" }), name).notes).toHaveLength(2);
    const found = phraseNotes(read({ amount_from_last: true, last: item, similar: item }), name);
    expect(found.notes.join(" ")).toMatch(/O valor é o do último.*A categoria é a que você usou/);
    expect(found.warn).toMatch(/Já existe um de R\$\s45,00: Padaria, .* em Conta azul/);
    expect(phraseNotes(read({}), name)).toEqual({ warn: null, notes: [] });
  });
});

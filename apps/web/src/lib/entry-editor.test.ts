import { describe, expect, it } from "vitest";

import type { FinanceTransaction } from "./api";
import {
  canLink,
  changeOf,
  type Draft,
  draftOf,
  entryValue,
  installmentValues,
  linkAmount,
  linkTo,
  missingProblem,
  missingRest,
  newMissing,
  newDraft,
  OWN_MONEY,
  peopleShares,
  readDraft,
  type Ready,
  sumsOf,
  unlinkFrom,
  linkDebt,
  withPurpose,
} from "./entry-editor";

const draft = (over: Partial<Draft> = {}) =>
  newDraft({
    account_id: "a",
    posted_on: "2026-11-10",
    amount: "100,00",
    name: "Jantar",
    ...over,
  });
const person = (who: string, value = "") => ({
  who,
  value,
  remind_on: "2026-12-01",
  note: null,
});
const tx = (over: Partial<FinanceTransaction> = {}) =>
  ({
    id: "t",
    account_id: "a",
    posted_on: "2026-11-10",
    amount: "-100.00",
    currency: "BRL",
    description: "PIX FULANO",
    title: null,
    note: null,
    category_id: null,
    subcategory_id: null,
    is_fixed: null,
    origin: "ofx",
    tags: [],
    reconciled: false,
    reimbursed: "0.00",
    own_share: null,
    parts: [],
    ...over,
  }) as FinanceTransaction;
const ready = (value: Ready | string) => {
  if (typeof value === "string") throw new Error(value);
  return value;
};

describe("divisão por pessoa", () => {
  it("igual: os centavos que sobram ficam com quem paga, ou com os primeiros", () => {
    const people = [person("Bia"), person("Caio")];
    expect(peopleShares(draft({ people }))).toEqual(["33.33", "33.33"]);
    expect(sumsOf(draft({ people }))?.own).toBe("33.34");
    const without = draft({ people: [...people, person("Davi")], withMe: false });
    expect(peopleShares(without)).toEqual(["33.34", "33.33", "33.33"]);
    expect(sumsOf(without)?.own).toBe("0.00");
  });

  it("por porcentagem e por valor", () => {
    const percent = draft({ split: "percent", people: [person("Bia", "12,5"), person("Caio")] });
    expect(peopleShares(percent)).toEqual(["12.50", null]);
    expect(readDraft(percent, null)).toBe("Diga quanto cada pessoa deve.");
    const value = draft({ split: "value", people: [person("Bia", "120")] });
    expect(readDraft(value, null)).toMatch(/somam mais que o gasto/);
  });
});

describe("parcelas", () => {
  it("a conta é a da parcela, e o pedido leva o total", () => {
    expect(installmentValues("100.00", 3)).toEqual(["33.34", "33.33"]);
    const first = draft({ repeat: "installments", count: "3" });
    expect(entryValue(first)).toBe("33.34");
    expect(entryValue({ ...first, number: "2" })).toBe("33.33");
    const { body, repeat } = ready(readDraft(first, null));
    expect(body.base?.amount).toBe("-100.00");
    expect(repeat).toEqual({ kind: "installments", count: 3, number: 1 });
    expect(readDraft({ ...first, number: "4" }, null)).toMatch(/não pode passar/);
    expect(readDraft(draft({ repeat: "every", end: "2026-10" }), null)).toMatch(/último mês/);
  });
});

describe("partes e ligações", () => {
  it("o resto fica na categoria principal e nunca zera", () => {
    const part = { category_id: "lazer", subcategory_id: "", amount: "30" };
    const split = draft({ category_id: "mercado", parts: [part] });
    expect(sumsOf(split)?.rest).toBe("70.00");
    expect(ready(readDraft(split, null)).body.parts).toEqual([
      { category_id: "lazer", subcategory_id: null, amount: "30.00" },
    ]);
    expect(readDraft({ ...split, category_id: "" }, null)).toMatch(/do que sobra/);
    expect(readDraft({ ...split, parts: [{ ...part, amount: "100" }] }, null)).toMatch(/menos/);
  });

  it("a ligação nova recebe só o que cabe dos dois lados", () => {
    const other = tx({ id: "o", amount: "80.00" });
    const one = draft({ links: [{ other, room: "80.00", amount: "80,00" }] });
    expect(linkAmount(one, "50.00")).toBe("20.00");
    expect(linkAmount(draft(), "50.00")).toBe("50.00");
    const over = draft({ links: [{ other, room: "80.00", amount: "81" }] });
    expect(readDraft(over, null)).toMatch(/cada ligação/);
  });
});

describe("o que vai no pedido", () => {
  it("do banco: sem data nem valor, e pessoas e ligações só se mudaram", () => {
    const item = tx({ own_share: "40.00" });
    const opened = draftOf({
      transaction: item,
      links: [],
      people: [],
      debts: [],
      payment: null,
      rule: null,
    });
    const saved = { item, draft: opened };
    const { body } = ready(readDraft({ ...opened, name: "Aspirador" }, saved));
    expect(body).toMatchObject({ base: null, title: "Aspirador", people: null, links: null });
    const shared = ready(readDraft({ ...opened, people: [person("Bia")] }, saved)).body;
    expect(shared.people).toEqual([
      { who: "Bia", amount: "50.00", remind_on: "2026-12-01", note: null },
    ]);
  });

  it("à mão: o nome é a descrição; com nome próprio, muda só ele", () => {
    const item = tx({ origin: "manual", description: "Feira" });
    const opened = draftOf({
      transaction: item,
      links: [],
      people: [],
      debts: [],
      payment: null,
      rule: null,
    });
    const plain = ready(readDraft({ ...opened, name: "Mercado" }, { item, draft: opened })).body;
    expect([plain.base?.description, plain.title]).toEqual(["Mercado", null]);
    const named = tx({ origin: "manual", description: "TV parcela 1/3", title: "TV" });
    const start = draftOf({
      transaction: named,
      links: [],
      people: [],
      debts: [],
      payment: null,
      rule: null,
    });
    const body = ready(readDraft({ ...start, name: "Tela" }, { item: named, draft: start })).body;
    expect([body.base?.description, body.title]).toEqual(["TV parcela 1/3", "Tela"]);
  });

  it("valor novo à mão: refaz a divisão com ele", () => {
    const item = tx({ origin: "manual", description: "Jantar", own_share: "50.00" });
    const people = [{ who: "Bia", amount: "50.00", remind_on: "2026-12-01", note: null }];
    const opened = draftOf({
      transaction: item,
      links: [],
      people,
      debts: [],
      payment: null,
      rule: null,
    });
    const saved = { item, draft: opened };
    expect(ready(readDraft(opened, saved)).body.people).toBeNull();
    expect(ready(readDraft({ ...opened, amount: "80" }, saved)).body.people).toHaveLength(1);
  });

  it("dinheiro da própria pessoa não leva categoria nem partes; e o que falta é dito", () => {
    const part = { category_id: "x", subcategory_id: "", amount: "1" };
    const own = ready(readDraft(draft({ category_id: OWN_MONEY, parts: [part] }), null)).body;
    expect([own.category_id, own.parts]).toEqual([null, []]);
    expect(readDraft(draft({ amount: "" }), null)).toMatch(/Informe o valor/);
    expect(readDraft(draft({ name: " " }), null)).toBe("Diga o que foi.");
  });
});

describe("o outro lado que falta", () => {
  const income = draft({ direction: "in", amount: "900,00", name: "Pix" });
  const bill = { id: "f", name: "Fatura", posted_on: "2026-12-09", room: "2000.00" };
  const purchase = (over = {}) =>
    newMissing(income, { account_id: "c", name: "Supermercado", ...over });

  it("começa com o que sobra e com a data de referência", () => {
    expect(purchase()).toMatchObject({ amount: "900,00", posted_on: "2026-11-10" });
    const dated = newMissing({ ...income, reference_on: "2026-11-02" }, { account_id: "c" });
    expect(dated.posted_on).toBe("2026-11-02");
  });

  it("vai no pedido já ligada e saindo da fatura", () => {
    const item = purchase({ within: true, payment: bill, category_id: "m", who: " Bia " });
    expect(missingProblem(income, item)).toBeNull();
    const { body } = ready(readDraft({ ...income, created: [item] }, null));
    expect(body.missing).toEqual([
      {
        account_id: "c",
        posted_on: "2026-11-10",
        amount: "900.00",
        description: "Supermercado",
        link: "900.00",
        category_id: "m",
        subcategory_id: null,
        note: null,
        who: "Bia",
        rest_on: null,
        payment_id: "f",
      },
    ]);
    expect(sumsOf({ ...income, created: [item] })).toMatchObject({ linked: "900.00", own: "0.00" });
  });

  it("compra maior: liga o que voltou e o resto fica a receber", () => {
    const item = purchase({ amount: "1.000,00", rest: "owed" });
    expect(missingRest(income, item)).toBe("100.00");
    expect(missingProblem(income, item)).toContain("quem ainda te deve");
    const full = { ...item, who: "Bia", remind_on: "2026-12-20" };
    expect(missingProblem(income, full)).toBeNull();
    const { body } = ready(readDraft({ ...income, created: [full] }, null));
    expect(body.missing[0]).toMatchObject({
      amount: "1000.00",
      link: "900.00",
      rest_on: "2026-12-20",
    });
  });

  it("não deixa salvar com o formulário aberto nem sem valor livre", () => {
    expect(readDraft({ ...income, missing: purchase() }, null)).toContain("Falta adicionar");
    const two = { ...income, created: [purchase(), purchase()] };
    expect(readDraft(two, null)).toContain("Não sobra valor");
    expect(missingProblem(income, purchase({ within: true }))).toContain("Escolha o pagamento");
    const small = purchase({ within: true, payment: { ...bill, room: "100.00" } });
    expect(missingProblem(income, small)).toContain("maior do que sobra");
  });
});

describe("o que é este dinheiro", () => {
  const neutral = (id: string) => id === OWN_MONEY || id === "caixinha";

  it("ao mudar, sai o que não combina; ao voltar, volta o que estava gravado", () => {
    const start = draft({ purpose: "people", category_id: "m", people: [person("Bia", "10")] });
    const moved = withPurpose(start, "moved", start, neutral);
    expect(moved).toMatchObject({ people: [], category_id: "", parts: [] });
    const back = withPurpose(moved, "people", start, neutral);
    expect(back).toMatchObject({ people: start.people, category_id: "m" });
    const box = draft({ purpose: "moved", category_id: "caixinha" });
    expect(withPurpose(box, "mine", box, neutral).category_id).toBe("");
    expect(withPurpose(box, "card", box, neutral).category_id).toBe("");
  });

  it("não salva sem dizer a outra ponta", () => {
    expect(readDraft(draft({ purpose: "card" }), null)).toBe("Escolha o cartão da fatura.");
    expect(readDraft(draft({ purpose: "moved" }), null)).toBe("Diga para onde foi o dinheiro.");
    expect(ready(readDraft(draft({ purpose: "moved", move_to: "b" }), null)).body.links).toBeNull();
    expect(
      ready(readDraft(draft({ purpose: "moved", category_id: OWN_MONEY }), null)).body.category_id,
    ).toBeNull();
  });
});

describe("paguei o que eu devia", () => {
  const irmao = {
    id: "d1",
    who: "Bia",
    note: "Batata",
    amount: "11.99",
    bought_on: "2026-12-20",
    remind_on: null,
    paid_on: null,
    payment: null,
    method: null,
  };
  const start = draft({ amount: "50,00" });
  const owed = withPurpose(start, "owed", start, () => false);

  it("uma compra nova sem valor é o pagamento inteiro; sem nome, não salva", () => {
    expect(readDraft(owed, null)).toBe("Diga quem comprou para você.");
    const debts = [{ ...owed.debts[0], who: " Bia ", note: "Batata" }];
    expect(ready(readDraft({ ...owed, debts }, null)).body.debts).toEqual([
      { id: null, who: "Bia", note: "Batata", bought_on: null, amount: "50.00" },
    ]);
  });

  it("a já anotada toma o lugar da linha em branco, e a soma não passa do pagamento", () => {
    const debts = linkDebt(owed, irmao);
    expect(debts).toHaveLength(1);
    const { body } = ready(readDraft({ ...owed, debts }, null));
    expect(body.debts).toEqual([
      { id: "d1", who: null, note: null, bought_on: null, amount: "11.99" },
    ]);
    // Cabe só o que o pagamento tem: o resto continua a pagar.
    expect(linkDebt({ ...owed, amount: "10,00" }, irmao)[0].amount).toBe("10,00");
    const over = [{ ...debts[0], amount: "50,01" }];
    expect(readDraft({ ...owed, debts: over }, null)).toBe(
      "As compras somam mais que o pagamento.",
    );
  });

  it("mudar a resposta tira as dívidas; voltar traz as gravadas", () => {
    const saved = { ...owed, debts: linkDebt(owed, irmao) };
    const mine = withPurpose(saved, "mine", saved, () => false);
    expect(mine.debts).toEqual([]);
    expect(withPurpose(mine, "owed", saved, () => false).debts).toEqual(saved.debts);
  });
});

describe("quem devia já pagou", () => {
  const pix = tx({ id: "pix", amount: "80.00", description: "Transferencia recebida BIA SOUZA" });
  const owed = draft({
    amount: "79,90",
    purpose: "people",
    split: "value",
    people: [person("Bía", "79,90")],
  });

  it("a entrada quita a dívida inteira, com os centavos a mais de troco", () => {
    expect(canLink(owed, pix)).toBe(true);
    const paid = { ...owed, ...linkTo(owed, pix, "80.00") };
    expect(paid.people).toEqual([]);
    expect(paid.links[0]).toMatchObject({ amount: "79,90" });
    expect(changeOf(paid.links[0])).toBe("0.10");
    expect(sumsOf(paid)?.own).toBe("0.00");
    const { body } = ready(readDraft(paid, null));
    expect(body.links).toEqual([{ other_id: "pix", amount: "79.90", who: "Bía" }]);
    // Tirou a ligação: a dívida volta.
    expect(unlinkFrom(paid, 0)).toMatchObject({
      links: [],
      people: [{ who: "Bía", value: "79,90" }],
    });
  });

  it("pagou uma parte: deve o resto, e o que é da dona não muda", () => {
    const two = draft({ people: [person("Bia"), person("Caio")] }); // 33,33 de cada
    const part = { ...two, ...linkTo(two, pix, "20.00") };
    expect(part.people.map((p) => [p.who, p.value])).toEqual([
      ["Bia", "13,33"],
      ["Caio", "33,33"],
    ]);
    expect(sumsOf(part)?.own).toBe("33.34");
    expect(changeOf({ ...part.links[0], room: "200.00" })).toBeNull();
  });

  it("não adivinha entre duas pessoas sem o nome na entrada", () => {
    const other = tx({ amount: "50.00", description: "PIX RECEBIDO" });
    const two = draft({ withMe: false, people: [person("Bia"), person("Caio")] });
    expect(canLink(two, other)).toBe(false);
    expect(canLink(owed, other)).toBe(true); // uma pessoa só: é dela
  });
});

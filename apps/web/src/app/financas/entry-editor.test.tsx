import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { Entry, FinanceAccount, FinanceTransaction, Subcategory } from "@/lib/api";
import { newDraft } from "@/lib/entry-editor";
import type { FinanceCategory } from "@/lib/finance";

import { EntryForm } from "./entry-editor";
import { PeopleSection } from "./entry-split";
import { CategoryDetails } from "./subcategory-list";

vi.mock("@/components/confirm-dialog", () => ({ useConfirm: () => async () => true }));
vi.mock("@/components/use-resource", () => ({
  useResource: () => ({ state: { kind: "loading" }, reload: async () => undefined }),
}));

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const nothing = async () => undefined;
const accounts = [
  { id: "a", name: "Conta azul", kind: "checking", currency: "BRL" },
  { id: "c", name: "Cartão", kind: "credit_card", currency: "BRL" },
] as FinanceAccount[];
const categories = [
  { id: "m", kind: "expense", name: "Mercado", neutral: false, fallback: false },
  { id: "l", kind: "expense", name: "Lazer", neutral: false, fallback: false },
  { id: "s", kind: "income", name: "Salário", neutral: false, fallback: false },
] as FinanceCategory[];
const wine: Subcategory = {
  id: "v",
  category_id: "l",
  name: "Vinho",
  nature: null,
  is_fixed: false,
};
const tx = (over: Partial<FinanceTransaction>) =>
  ({
    id: "t",
    account_id: "a",
    posted_on: "2026-11-10",
    amount: "-100.00",
    currency: "BRL",
    description: "SUPERMERCADO EXEMPLO 123",
    title: null,
    note: null,
    category_id: "m",
    subcategory_id: null,
    is_fixed: null,
    origin: "ofx",
    transfer_id: null,
    tags: [],
    reconciled: false,
    reimbursed: "0.00",
    own_share: null,
    parts: [],
    installment: null,
    invoice: null,
    reference_on: null,
    paid_with: null,
    reminder: null,
    reminder_on: null,
    related: [],
    ...over,
  }) as FinanceTransaction;
const form = (entry: Entry | null, more: Partial<React.ComponentProps<typeof EntryForm>> = {}) =>
  text(
    <EntryForm
      entry={entry}
      subcategories={[wine]}
      accounts={accounts}
      categories={categories}
      notice={null}
      onReload={nothing}
      onCreated={() => undefined}
      onChanged={nothing}
      onClose={() => undefined}
      {...more}
    />,
  );

describe("lançamento por inteiro", () => {
  it("novo: valor, data e conta, com parcelas e tudo no mesmo lugar", () => {
    const shown = form(null, { initial: { amount: "100", repeat: "installments", count: "3" } });
    for (const part of [
      "Valor total da compra",
      "Parcelas e repetição",
      "Várias categorias",
      "O que é este dinheiro?",
      "Paguei por alguém ou dividi",
      "Foi para outra conta minha",
      "Paguei a fatura do cartão",
      "Garantia até",
    ])
      expect(shown).toContain(part);
    expect(shown).toMatch(/A 1ª de R\$\s33,34 e 2 outras de R\$\s33,33/);
    expect(shown).not.toContain("Excluir");
  });

  it("do banco: data, valor e conta só aparecem; não dá para excluir", () => {
    const item = tx({ installment: { number: 5, total: 10 }, invoice: "2026-12-01" });
    const shown = form(
      { transaction: item, links: [], people: [], debts: [], payment: null, rule: null },
      { onNext: () => undefined },
    );
    expect(shown).toContain("SUPERMERCADO EXEMPLO 123");
    expect(shown).toMatch(/Parcela 5 de 10/);
    expect(shown).toContain("Salvar e ir para o próximo");
    for (const part of ["Valor total", "Conta ou cartão", "Parcelas e repetição", "Excluir"])
      expect(shown).not.toContain(part);
  });

  it("o que já tem partes, pessoas e ligações abre com a soma", () => {
    const other = tx({ id: "o", amount: "20.00", description: "Pix da Bia", reimbursed: "20.00" });
    const shown = form({
      transaction: tx({
        own_share: "50.00",
        parts: [{ category_id: "l", subcategory_id: "v", amount: "40.00" }],
      }),
      links: [{ id: "k", other, amount: "20.00" }],
      people: [{ who: "Caio", amount: "30.00", remind_on: "2026-12-01", note: null }],
      debts: [],
      payment: null,
      rule: null,
    });
    expect(shown).toMatch(/R\$\s40,00 em outras categorias; R\$\s60,00 em Mercado/);
    expect(shown).toMatch(/Te devem R\$\s30,00\. São seus R\$\s50,00/);
    expect(shown).toMatch(/Voltaram R\$\s20,00 de R\$\s100,00\. Ficam R\$\s50,00 seus/);
  });

  it("a escolha diferente da regra oferece corrigir a regra", () => {
    const rule = { pattern: "PADARIA", category_id: "l" } as Entry["rule"];
    const shown = (category_id: string | null) =>
      form({
        transaction: tx({ category_id }),
        links: [],
        people: [],
        debts: [],
        payment: null,
        rule,
      });
    expect(shown("m")).toMatch(/A regra “PADARIA” diz Lazer\. Mudar a regra para Mercado/);
    expect(shown("l")).not.toContain("A regra");
    expect(shown(null)).not.toContain("A regra");
  });

  it("transferência não tem categoria nem divisão", () => {
    const shown = form({
      transaction: tx({ transfer_id: "x" }),
      links: [],
      people: [],
      debts: [],
      payment: null,
      rule: null,
    });
    expect(shown).toContain("Não é transferência");
    expect(shown).not.toContain("O que é este dinheiro?");
  });

  it("a entrada usa receitas; no cartão, a entrada é estorno de um gasto", () => {
    const entry = (over: Partial<FinanceTransaction>) =>
      form({
        transaction: tx({ amount: "100.00", category_id: null, ...over }),
        links: [],
        people: [],
        debts: [],
        payment: null,
        rule: null,
      });
    expect(entry({})).toMatch(/Salário .*Veio de outra conta minha/);
    const card = entry({ account_id: "c" });
    expect(card).toContain("Mercado");
    expect(card).not.toMatch(/Salário|Caixinha/);
  });
});

it("dividido sem dizer com quem: avisa que a divisão nova vale", () => {
  const shown = text(
    <PeopleSection
      draft={newDraft({ account_id: "a", posted_on: "2026-11-10", amount: "100" })}
      set={() => undefined}
      money={(value) => value}
      unnamed="40.00"
    />,
  );
  expect(shown).toContain("40.00 são seus, sem dizer quem deve o resto");
});

it("a categoria de receita não tem para que serve nem gasto fixo", () => {
  const details = (category: FinanceCategory) =>
    text(<CategoryDetails category={category} items={[wine]} run={nothing} />);
  expect(details(categories[1])).toMatch(/Para que serve.*Gasto fixo/);
  expect(details(categories[2])).not.toMatch(/Para que serve|Gasto fixo/);
});

describe("referência e o que falta", () => {
  it("data de referência e a fatura de que a compra saiu", () => {
    const entry = { links: [], people: [], debts: [], rule: null };
    const paid = tx({ id: "f", description: "FATURA CARTAO", posted_on: "2026-12-09" });
    const shown = form({ ...entry, transaction: tx({}), payment: paid });
    expect(shown).toContain("Data de referência (opcional)");
    expect(shown).toMatch(/Separada de .*09\/12\/2026/);
    expect(form({ ...entry, transaction: tx({}), payment: null })).not.toContain("Separada de");
  });

  it("entrada: lançar a compra que falta, separar da fatura ligada e o que será criado", () => {
    const pix = tx({ amount: "300.00", category_id: null });
    const bill = tx({ id: "f", amount: "-900.00", description: "FATURA CARTAO" });
    const entry: Entry = {
      transaction: pix,
      links: [{ id: "l", other: bill, amount: "200.00" }],
      people: [],
      debts: [],
      payment: null,
      rule: null,
    };
    const shown = form(entry);
    expect(shown).toContain("Lançar a compra que falta");
    expect(shown).toContain("Separar só a compra");
    expect(shown).not.toContain("Uma pessoa me devia"); // sem quem abra o acerto
    const back = tx({ id: "b", amount: "50.00", description: "PIX" });
    const spent = form({
      ...entry,
      transaction: tx({}),
      links: [{ id: "l", other: back, amount: "50.00" }],
    });
    expect(spent).toContain("Lançar a entrada que falta");
  });

  it("dinheiro que só mudou de conta: pergunta a outra ponta e esconde a categoria", () => {
    const shown = form(null, { initial: { direction: "in", purpose: "moved" } });
    expect(shown).toContain("De onde veio?");
    expect(shown).toContain("Caixinha, investimento ou conta fora do app");
    expect(shown).not.toContain("Subcategoria (opcional)");
    expect(form(null, { initial: { purpose: "card" } })).toContain("Qual cartão?");
    expect(form(null, { initial: { account_id: "c" } })).not.toContain("Paguei a fatura do cartão");
  });

  it("aplicação e resgate: escolhe a categoria fora dos totais e a subcategoria", () => {
    const neutral = { id: "rdb", name: "Investimentos", kind: "expense", neutral: true };
    const start = { purpose: "moved", category_id: "rdb", subcategory_id: "s1" } as const;
    for (const direction of ["out", "in"] as const) {
      const shown = form(null, {
        initial: { ...start, direction },
        categories: [neutral as never],
        subcategories: [{ id: "s1", category_id: "rdb", name: "RDB do banco" } as never],
      });
      expect(shown).toContain("Investimentos");
      expect(shown).toContain("Subcategoria (opcional)");
      expect(shown).toContain("RDB do banco");
      expect(shown).toContain("+ Nova categoria de investimento");
    }
  });

  it("paguei o que eu devia: pede quem comprou e mantém a categoria do gasto", () => {
    const paid = form({
      transaction: tx({}),
      links: [],
      people: [],
      payment: null,
      rule: null,
      debts: [
        {
          id: "d",
          who: "Bia",
          note: "Batata",
          amount: "11.99",
          bought_on: "2026-12-20",
          remind_on: null,
          paid_on: "2027-01-02",
          payment: null,
          method: null,
        },
      ],
    });
    expect(paid).toContain("Batata · 20/12/2026");
    expect(paid).toContain("Quanto deste pagamento");
    expect(paid).toContain("Subcategoria (opcional)");
    expect(paid).toContain("Não lance a compra também");
  });
});

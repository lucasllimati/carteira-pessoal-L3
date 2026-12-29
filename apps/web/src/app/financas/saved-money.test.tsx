import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { BoxUse, FinanceTransaction, Receivable } from "@/lib/api";
import type { CategoryTotal, FinanceCategory } from "@/lib/finance";

import { BoxUsesCard, gapText } from "./box-uses-card";
import { countedAsSpending, MovedMoney } from "./moved-money-card";
import { ReceivableList } from "./receivables-tab";
import { cardSpending, InvoiceNote, OwedNote } from "./summary-tab";

vi.mock("@/components/confirm-dialog", () => ({ useConfirm: () => async () => true }));

const run = vi.fn();
const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const tx = (id: string, description: string, amount: string) =>
  ({ id, description, amount, currency: "BRL", posted_on: "2026-11-10" }) as FinanceTransaction;
const category = (id: string, name: string, neutral = false) =>
  ({ id, name, neutral, kind: "expense" }) as FinanceCategory;

describe("Pago com a caixinha", () => {
  const use = (over: Partial<BoxUse>): BoxUse => ({
    withdrawal: tx("w", "Resgate RDB", "80.00"),
    expenses: [tx("e", "Internet", "-79.90")],
    suggested: true,
    ...over,
  });
  const card = (items: BoxUse[], hidden = false) =>
    text(<BoxUsesCard data={{ items, covered: "79.90" }} hidden={hidden} busy={false} run={run} />);

  it("pergunta com a compra e a sobra à vista, e esconde os valores", () => {
    expect(card([use({})])).toMatch(/você tirou R\$\s80,00 \. Foi para pagar esta compra\?/);
    expect(card([use({})])).toMatch(/Internet .* Sobram R\$\s0,10\./);
    expect(card([use({})], true)).not.toMatch(/80,00|79,90|0,10/);
    expect(card([use({ expenses: [], suggested: false })])).toContain("Resgates sem compra ligada");
    expect(card([])).toBe("");
  });

  it("diz se a compra passou do resgate", () => {
    const money = (value: string) => value;
    expect(gapText("40.00", "40.00", money)).toBe("");
    expect(gapText("40.00", "42.50", money)).toBe("Passou 2.50 do resgate.");
  });
});

describe("Guardado e investido", () => {
  const month = (month: string, stored: string, taken: string) => ({ month, stored, taken });
  const data = {
    months: [month("2026-10", "500.00", "0.00"), month("2026-11", "300.00", "100.00")],
    categories: [
      { category_id: "g", account_id: null, stored: "200.00", taken: "0.00", count: 1 },
      { category_id: null, account_id: "r", stored: "100.00", taken: "0.00", count: 1 },
    ],
    total_stored: "800.00",
    total_taken: "100.00",
  };
  const show = (hidden: boolean) =>
    text(
      <MovedMoney
        month="2026-11"
        data={data}
        categories={[category("g", "Guardado na caixinha", true)]}
        accounts={[{ id: "r", name: "Rico" }]}
        counted={[{ category: category("i", "Investimentos"), total: "250.00" }]}
        hidden={hidden}
        busy={false}
        error={null}
        onLeaveOut={run}
      />,
    );

  it("mostra o mês, a diferença e o que ainda conta como gasto", () => {
    expect(show(false)).toMatch(/Guardou a mais R\$\s200,00/);
    expect(show(false)).toMatch(/Corretora: Rico guardou R\$\s100,00/);
    expect(show(false)).toMatch(
      /“Investimentos” está contando como gasto \( ?R\$\s250,00 no mês\)/,
    );
    expect(show(false)).toMatch(/Diferença: R\$\s700,00/);
    expect(show(true)).not.toMatch(/200,00|250,00|700,00/);
  });

  it("acha pelo nome só as que ainda somam no mês", () => {
    const totals = [
      { category_id: "i", kind: "expense", currency: "BRL", total: "250.00", count: 1 },
      { category_id: "m", kind: "expense", currency: "BRL", total: "90.00", count: 1 },
    ] as CategoryTotal[];
    const all = [
      category("i", "Investimentos"),
      category("m", "Mercado"),
      category("p", "Poupança"),
      category("g", "Caixinha", true),
    ];
    expect(countedAsSpending(all, totals).map((r) => r.category.id)).toEqual(["i"]);
  });
});

describe("Fatura num gasto só", () => {
  it("avisa quem não tem o cartão cadastrado", () => {
    const totals = [
      { category_id: "c", kind: "expense", currency: "BRL", total: "900.00", count: 1 },
    ] as CategoryTotal[];
    const total = cardSpending(totals, [category("c", "Cartão de Crédito")]);
    const note = (hasCard: boolean) =>
      text(<InvoiceNote hasCard={hasCard} total={total} hidden={false} onOpen={run} />);
    expect(note(false)).toMatch(/um gasto só \(\s?R\$\s900,00/);
    expect(note(true)).toBe("");
  });
});

describe("A receber", () => {
  const item: Receivable = {
    id: "1",
    who: "Bia",
    note: "almoço",
    amount: "50.00",
    currency: "BRL",
    remind_on: "2026-01-01",
    monthly: true,
    settled_on: null,
    expense: null,
    since: "2026-01-01",
    given_up_on: null,
    payment: null,
    details: null,
    lent_on: null,
    due_on: null,
    income: null,
  };
  const list = (open: Receivable[], hidden = false, given_up: Receivable[] = []) =>
    text(
      <ReceivableList
        data={{ credits: [], open, received: [], given_up }}
        accounts={[]}
        categories={[]}
        hidden={hidden}
        onChanged={run}
      />,
    );

  it("mostra quem, quanto e quando; o gasto dividido pede um lembrete", () => {
    expect(list([item])).toMatch(/Bia almoço · todo mês Era para cobrar em 01\/01\/2026/);
    const split = { ...item, id: null, who: null, note: null, remind_on: null, monthly: false };
    const shown = list([{ ...split, expense: tx("e", "Mercado", "-100.00") }]);
    expect(shown).toMatch(/Falta dizer quem Mercado · pago em 10\/11\/2026 Sem lembrete/);
    expect(shown).toContain("Criar lembrete");
    expect(list([item], true)).not.toContain("50,00");
    expect(list([])).toContain("Ninguém te deve nada");
  });

  it("mostra prazo e observações, e liga só o que não se repete", () => {
    const full = {
      ...item,
      monthly: false,
      details: "Em 2 vezes",
      lent_on: "2025-12-20",
      due_on: "2026-01-10",
    };
    const shown = list([full]);
    expect(shown).toMatch(/almoço · emprestado em 20\/12\/2025/);
    expect(shown).toMatch(/O combinado era até 10\/01\/2026 Em 2 vezes/);
    expect(shown).toContain("Ligar a um lançamento");
    const linked = { ...full, lent_on: null, expense: tx("e", "Mercado", "-100.00") };
    expect(list([linked])).toMatch(/almoço · de Mercado, em 10\/11\/2026.*Desligar do gasto/);
  });

  it("mostra o pagamento reconhecido e o que a pessoa desistiu de receber", () => {
    const paid = { ...item, payment: tx("p", "Pix Bia", "20.00") };
    expect(list([paid])).toMatch(/Parece que Bia pagou: entrou R\$\s20,00 .*uma parte/);
    expect(list([paid], true)).not.toContain("20,00");
    const gone = { ...item, given_up_on: "2026-12-10" };
    expect(list([], false, [gone])).toMatch(/Desistiu neste ano R\$\s50,00/);
  });

  it("soma no Resumo com a categoria de terceiros", () => {
    const note = (receivable: string, owed: string) =>
      text(<OwedNote receivable={receivable} owed={owed} hidden={false} onOpen={run} />);
    expect(note("50.00", "25.00")).toMatch(/R\$\s75,00 .*Inclui R\$\s25,00/);
    expect(note("0.00", "0.00")).toBe("");
  });
});

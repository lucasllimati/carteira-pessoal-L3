import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { FinanceAccount, FinanceTransaction } from "@/lib/api";

import { AllTransactions } from "./reconcile-list";
import { LinkedReimbursements, MonthIncome, Receivables } from "./reconcile-tab";
import { SavingsFound } from "./savings-card";
import { LooseIncomeNote } from "./summary-tab";

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const tx = (over: Partial<FinanceTransaction>) =>
  ({
    id: "x",
    posted_on: "2026-11-10",
    currency: "BRL",
    description: "Supermercado",
    amount: "-1500.00",
    reimbursed: "0.00",
    own_share: null,
    ...over,
  }) as FinanceTransaction;
const run = vi.fn();

describe("Conciliar", () => {
  it("mostra a renda por origem e o que falta conferir", () => {
    const row = {
      currency: "BRL" as const,
      sources: [{ key: "s", label: "Salário", total: "1000.00", count: 1, width: 100 }],
      income: "1000.00",
      loose: "250.00",
      spent: "500.00",
      left: "500.00",
    };
    const shown = text(<MonthIncome month="2026-11" rows={[row]} entries={1} hidden={false} />);
    expect(shown).toContain("Salário");
    expect(shown).toContain("1 entrada sem origem ainda soma");
    expect(text(<MonthIncome month="2026-11" rows={[row]} entries={0} hidden />)).not.toMatch(
      /1\.000|sem origem ainda/,
    );
  });

  const list = (items: FinanceTransaction[], pending: string[], hidden = false) =>
    text(
      <AllTransactions
        data={{
          totals: [],
          transactions: items,
          pending,
          expenses: [],
          incomes: [],
          reimbursements: [],
          receivable: [],
        }}
        accounts={
          [
            { id: "a", name: "Conta", kind: "checking" },
            { id: "c", name: "Cartão azul", kind: "credit_card" },
          ] as FinanceAccount[]
        }
        categories={[]}
        hidden={hidden}
        busy={false}
        run={run}
      />,
    );

  it("a lista junta contas e cartões, e cada lado tem as suas respostas", () => {
    const items = [
      tx({ id: "1", account_id: "a", description: "Pix da Bia", amount: "500.00" }),
      tx({ id: "2", account_id: "c", description: "Loja" }),
      tx({ id: "3", account_id: "c", description: "Estorno da loja", amount: "7.00" }),
      tx({ id: "4", account_id: "a", transfer_id: "t", description: "Já resolvida" }),
    ];
    const shown = list(items, ["1", "2", "3"]);
    for (const part of [
      "1 de 4 transações resolvidas",
      "Cartão azul",
      "É renda: escolha a origem",
      "É dinheiro meu que voltou",
      "É gasto: escolha a categoria",
      "Me devolveram",
      "É estorno: escolha a categoria",
    ])
      expect(shown).toContain(part);
    // Abre no que falta; o resto fica em "Todas".
    expect(shown).not.toContain("Já resolvida");
    expect(list(items, ["1"], true)).not.toContain("500,00");
  });

  it("com tudo resolvido, a lista mostra o que cada uma é", () => {
    const shown = list([tx({ id: "4", account_id: "a", transfer_id: "t" })], []);
    expect(shown).toContain("Tudo conciliado neste mês");
    expect(shown).toContain("Transferência entre contas");
  });

  it("o reembolso ligado diz a parte que ficou com a pessoa", () => {
    const shown = text(
      <LinkedReimbursements
        items={[
          {
            id: "r",
            amount: "1000.00",
            expense: tx({ reimbursed: "1000.00" }),
            income: tx({ description: "Pix", amount: "1000.00", reimbursed: "1000.00" }),
          },
        ]}
        hidden={false}
        busy={false}
        run={run}
      />,
    );
    expect(shown).toMatch(/sua parte agora é R\$\s500,00/);
  });

  it("a caixinha achada mostra quanto entrou e saiu, e respeita o olho", () => {
    const data = {
      found: [{ pattern: "RESGATE RDB", stored: "0.00", taken: "1500.00", count: 2 }],
      month: { stored: "0.00", taken: "0.00", count: 0 },
    };
    const shown = (hidden: boolean) =>
      text(<SavingsFound data={data} hidden={hidden} busy={false} onLeaveOut={run} />);
    expect(shown(false)).toMatch(/“RESGATE RDB” \(2 lançamentos\): tirou R\$\s1\.500,00/);
    expect(shown(true)).not.toContain("1.500");
  });

  it("o Resumo só avisa quando há entrada sem origem", () => {
    const total = { kind: "income" as const, currency: "BRL" as const, total: "80.00", count: 2 };
    const note = (category_id: string | null) =>
      text(
        <LooseIncomeNote totals={[{ ...total, category_id }]} hidden={false} onReconcile={run} />,
      );
    expect(note(null)).toContain("2 entradas sem origem somam");
    expect(note("sal")).toBe("");
  });

  it("o gasto dividido aparece no que falta receber e na linha", () => {
    const split = tx({ id: "1", account_id: "a", own_share: "500.00", reimbursed: "400.00" });
    const missing = (hidden: boolean) =>
      text(<Receivables items={[{ expense: split, missing: "600.00" }]} hidden={hidden} />);
    expect(missing(false)).toContain("600,00");
    expect(missing(true)).not.toContain("600,00");
    expect(text(<Receivables items={[]} hidden={false} />)).toBe("");
    expect(list([split], ["1"])).toMatch(
      /Dividido: sua parte é R\$\s500,00 ; falta receber R\$\s600,00|Dividido: sua parte é R\$\s500,00; falta receber R\$\s600,00/,
    );
  });
});

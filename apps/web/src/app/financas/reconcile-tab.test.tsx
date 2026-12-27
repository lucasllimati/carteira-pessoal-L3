import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { CategoryGuess, FinanceAccount, FinanceTransaction } from "@/lib/api";

import { AllTransactions } from "./reconcile-list";
import { LinkedReimbursements, MonthIncome, Receivables } from "./reconcile-tab";
import { choicesFor } from "./resolve-panel";
import { SavingsFound } from "./savings-card";
import { ToReconcileNote } from "./summary-tab";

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
    const shown = text(<MonthIncome month="2026-11" rows={[row]} hidden={false} />);
    expect(shown).toContain("Salário");
    expect(shown).toMatch(/Entraram mais R\$\s250,00 que você/);
    expect(text(<MonthIncome month="2026-11" rows={[row]} hidden />)).not.toMatch(/1\.000|250/);
  });

  const list = (
    items: FinanceTransaction[],
    pending: string[],
    hidden = false,
    guesses: CategoryGuess[] = [],
    fromBox: string[] = [],
  ) =>
    text(
      <AllTransactions
        fromBox={new Set(fromBox)}
        data={{
          totals: [],
          transactions: items,
          pending,
          suggestions: [],
          guesses,
          reimbursements: [],
          receivable: [],
          other_months: [{ month: "2026-10", count: 2 }],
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
        error={null}
        run={run}
        onMonth={run}
      />,
    );

  it("a lista junta contas e cartões, e diz o que falta, também nos outros meses", () => {
    const items = [
      tx({ id: "1", account_id: "a", description: "Pix da Bia", amount: "500.00" }),
      tx({ id: "2", account_id: "c", description: "Loja" }),
      tx({ id: "3", account_id: "c", description: "Estorno da loja", amount: "7.00" }),
      tx({ id: "4", account_id: "a", transfer_id: "t", description: "Já resolvida" }),
    ];
    const shown = list(items, ["1", "2", "3"]);
    for (const part of [
      "Faltam 3 de 4 transações",
      "Cartão azul",
      "Resolver uma por uma",
      "Novo lançamento",
      "outubro de 2026 (2)",
    ])
      expect(shown).toContain(part);
    // Abre no que falta; o resto fica em "Todas".
    expect(shown).not.toContain("Já resolvida");
    expect(list(items, ["1"], true)).not.toContain("500,00");
  });

  it("cada lado tem as suas respostas, e o cartão não tem caixinha", () => {
    const titles = (out: boolean, card: boolean) => choicesFor(out, card).map((c) => c.title);
    expect(titles(false, false)).toEqual(["É renda", "Estão me devolvendo", "Já era meu"]);
    expect(titles(true, false)).toEqual([
      "É gasto meu",
      "Paguei por outra pessoa",
      "Continua sendo meu",
    ]);
    expect(titles(false, true)).toEqual(["É estorno", "Estão me devolvendo"]);
    expect(titles(true, true)).toEqual(["É gasto meu", "Paguei por outra pessoa"]);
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

  it("o Resumo avisa quando falta conciliar", () => {
    const note = (waiting: number) => text(<ToReconcileNote waiting={waiting} onReconcile={run} />);
    expect(note(2)).toContain("Faltam 2 transações");
    expect(note(1)).toContain("Falta 1 transação");
    expect(note(0)).toBe("");
  });

  it("o gasto dividido aparece no que falta receber e na linha", () => {
    const split = tx({ id: "1", account_id: "a", own_share: "500.00", reimbursed: "400.00" });
    const missing = (hidden: boolean) =>
      text(
        <Receivables
          items={[{ expense: split, missing: "600.00" }]}
          hidden={hidden}
          onOpen={run}
        />,
      );
    expect(missing(false)).toContain("600,00");
    expect(missing(true)).not.toContain("600,00");
    expect(text(<Receivables items={[]} hidden={false} onOpen={run} />)).toBe("");
    expect(list([split], ["1"])).toMatch(/Sua parte: R\$\s500,00 · falta receber R\$\s600,00/);
  });

  it("sugere a categoria, mostra o nome que a pessoa deu e o que a caixinha pagou", () => {
    const guess = (transaction_id: string, name: string): CategoryGuess => ({
      transaction_id,
      kind: "expense",
      category_id: null,
      name,
      source: "word",
    });
    const items = [
      tx({ id: "1", description: "Amazon", title: "Aspirador", amount: "-350.00" }),
      tx({ id: "2", description: "Drogaria", amount: "-20.00" }),
    ];
    const shown = list(
      items,
      ["1", "2"],
      false,
      [guess("1", "Compras"), guess("2", "Saúde")],
      ["2"],
    );
    expect(shown).toContain("O app reconheceu a categoria de 2 transações.");
    expect(shown).toContain("Compras (1), Saúde (1)");
    expect(shown).toMatch(/Aspirador .*Amazon/);
    expect(shown).toMatch(/É Saúde \?/);
    expect(shown).toContain("Pago com a caixinha");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { CategoryGuess, FinanceTransaction, Reconciliation } from "@/lib/api";
import type { Hint } from "@/lib/reconcile";

import { sharedKind } from "./bulk-edit";
import { LinkedReimbursements, MonthIncome, Receivables } from "./review-cards";
import { ReviewHead } from "./review-head";
import { SavingsFound } from "./savings-card";
import { ToReconcileNote } from "./summary-tab";
import { TransactionRow } from "./transaction-row";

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
    transfer_id: null,
    category_id: null,
    tags: [],
    paid_with: null,
    reminder: null,
    related: [],
    parts: [],
    ...over,
  }) as FinanceTransaction;
const run = vi.fn();

describe("Para resolver", () => {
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
        onEdit={run}
      />,
    );
    expect(shown).toMatch(/Editar a devolução Pix Desfazer a devolução Pix/);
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

  it("o Resumo avisa quando falta resolver", () => {
    const note = (waiting: number) => text(<ToReconcileNote waiting={waiting} onReconcile={run} />);
    expect(note(2)).toContain("Faltam 2 lançamentos");
    expect(note(1)).toContain("Falta 1 lançamento");
    expect(note(0)).toBe("");
  });

  const head = (over: Partial<Reconciliation>) =>
    text(
      <ReviewHead
        data={{
          totals: [],
          transactions: [tx({ id: "1" }), tx({ id: "2" }), tx({ id: "3" })],
          pending: ["1", "2"],
          suggestions: [],
          sums: [],
          guesses: [],
          reimbursements: [],
          receivable: [],
          other_months: [{ month: "2026-10", count: 2 }],
          ...over,
        }}
        guesses={[guess("1", "Compras"), guess("2", "Saúde")]}
        busy={false}
        onStart={run}
        onAccept={run}
        onMonth={run}
      />,
    );
  const guess = (transaction_id: string, name: string): CategoryGuess => ({
    transaction_id,
    kind: "expense",
    category_id: null,
    name,
    source: "history",
  });

  it("diz quanto falta, o que o app reconheceu e os outros meses", () => {
    const shown = head({});
    for (const part of [
      "Faltam 2 de 3 lançamentos",
      "Resolver um por um",
      "O app reconheceu a categoria de 2 lançamentos.",
      "Compras (1), Saúde (1)",
      "outubro de 2026 (2)",
    ])
      expect(shown).toContain(part);
    expect(head({ pending: [] })).toContain("Tudo resolvido neste mês.");
    expect(head({ pending: [] })).not.toContain("um por um");
    expect(head({ pending: [], transactions: [] })).toContain("Nenhum lançamento neste mês.");
  });

  const row = (
    item: FinanceTransaction,
    over: { hint?: Hint; hidden?: boolean; fromBox?: boolean; picked?: boolean } = {},
  ) =>
    text(
      <TransactionRow
        item={item}
        account="Conta"
        categories={[]}
        hidden={false}
        accountName={() => "Banco azul"}
        onPick={run}
        onEdit={run}
        onChoose={run}
        onReload={run}
        onChanged={run}
        {...over}
      />,
    );

  it("a linha traz a pergunta do app, e respeita o olho", () => {
    const expense = tx({ description: "Pizzaria", amount: "-90.00" });
    const pix = tx({ description: "Pix da Bia", amount: "45.00" });
    const refund: Hint = { kind: "refund", expense };
    expect(row(pix, { hint: refund })).toMatch(/É a devolução de Pizzaria .*90,00/);
    expect(row(pix, { hint: refund, hidden: true })).not.toMatch(/90,00|45,00/);
    const other = tx({ account_id: "b", amount: "-45.00" });
    expect(row(pix, { hint: { kind: "transfer", other } })).toMatch(
      /O mesmo valor saiu em Banco azul .*É transferência/,
    );
    const known: Hint = { kind: "category", guess: guess("x", "Saúde") };
    expect(row(expense, { hint: known })).toMatch(/É Saúde \?.*Foi o que você escolheu antes/);
    // Marcando vários, a linha só pergunta se entra na seleção.
    expect(row(expense, { hint: known, picked: true })).toContain("Marcar Pizzaria");
    expect(row(expense, { hint: known, picked: true })).not.toContain("É Saúde");
  });

  it("a linha diz a parte da pessoa, o nome dado e o que a caixinha pagou", () => {
    const split = tx({ own_share: "500.00", reimbursed: "400.00" });
    expect(row(split)).toMatch(/Sua parte: R\$\s500,00 · falta receber R\$\s600,00/);
    const named = row(tx({ description: "Amazon", title: "Aspirador" }), { fromBox: true });
    expect(named).toMatch(/Aspirador .*Amazon.*pago com a caixinha/);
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
  });

  it("ao mudar vários, a categoria só vale quando todos são do mesmo tipo", () => {
    const base = { transfer_id: null, account_id: "a" };
    const out = tx({ ...base, amount: "-1.00" });
    const got = tx({ ...base, amount: "1.00" });
    const refund = tx({ ...base, account_id: "card", amount: "1.00" });
    const cards = new Set(["card"]);
    expect(sharedKind([out, refund], cards)).toBe("expense"); // no cartão, entrada é estorno
    expect(sharedKind([got], cards)).toBe("income");
    expect(sharedKind([out, got], cards)).toBeNull();
    expect(sharedKind([out, tx({ ...base, transfer_id: "t" })], cards)).toBeNull();
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { FinanceImportResult, FinanceTransaction } from "@/lib/api";
import type { Hint } from "@/lib/reconcile";

import { importedText } from "./import-tab";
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
    description: "CANTINA",
    amount: "-20.00",
    reimbursed: "0.00",
    own_share: null,
    transfer_id: null,
    category_id: "c",
    category_source: null,
    tags: [],
    paid_with: null,
    reminder: null,
    related: [],
    parts: [],
    ...over,
  }) as FinanceTransaction;
const nothing = vi.fn();
const row = (item: FinanceTransaction, more: { hint?: Hint; hidden?: boolean } = {}) =>
  text(
    <TransactionRow
      item={item}
      account="Conta"
      categories={[]}
      hidden={more.hidden ?? false}
      hint={more.hint}
      accountName={() => "Conta"}
      onPick={nothing}
      onEdit={nothing}
      onChoose={nothing}
      onReload={nothing}
      onChanged={nothing}
    />,
  );

describe("o que o app faz sozinho", () => {
  it("a categoria automática aparece marcada, com desfazer", () => {
    expect(row(tx({ category_source: "auto" }))).toMatch(/automático.*sempre usa aqui.*Desfazer/);
    for (const category_source of ["rule", "manual", null] as const)
      expect(row(tx({ category_source }))).not.toContain("automático");
  });

  it("a soma diz com quem fecha o gasto, e respeita o olho", () => {
    const hint: Hint = {
      kind: "sum",
      expense: tx({ id: "j", description: "Jantar", amount: "-100.00" }),
      others: [tx({ id: "b", description: "Pix da Bia", amount: "63.00" })],
      ids: ["x", "b"],
    };
    const item = tx({ description: "Pix da Ana", amount: "37.00" });
    expect(row(item, { hint })).toMatch(/Com Pix da Bia \( ?R\$\s63,00\).*fecha Jantar.*100,00/);
    expect(row(item, { hint, hidden: true })).not.toMatch(/63|100/);
  });
});

it("o recado da importação conta o que o app pôs e o que a planilha completou", () => {
  const result = {
    inserted: 3,
    duplicates: 1,
    categorized: 2,
    automatic: 1,
    completed: 2,
    recurring_skipped: 3,
  } as FinanceImportResult;
  const shown = importedText(result);
  expect(shown).toContain("3 lançamentos novos, 1 já existia; 2 com categoria.");
  expect(shown).toContain("Em 1, o app pôs a que você sempre usa");
  expect(shown).toContain("2 que já estavam no app ganharam a categoria ou o nome da planilha.");
  expect(shown).toContain("1 linha ficou de fora por já estar no app.");
  expect(importedText({ ...result, automatic: 0, completed: 0, recurring_skipped: 0 })).toBe(
    "3 lançamentos novos, 1 já existia; 2 com categoria.",
  );
});

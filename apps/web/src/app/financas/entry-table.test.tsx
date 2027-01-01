import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type { Context } from "@/lib/entry-columns";
import type { Hint } from "@/lib/reconcile";
import { NO_PEOPLE } from "@/lib/transaction-details";

import { EntryTable } from "./entry-table";
import { acceptHints } from "./hint-note";

const run = vi.fn();
const tx = (over: Partial<api.FinanceTransaction>) =>
  ({
    id: "x",
    account_id: "a",
    posted_on: "2026-12-03",
    currency: "BRL",
    description: "Loja",
    title: null,
    amount: "-300.00",
    reimbursed: "0.00",
    own_share: "200.00",
    transfer_id: null,
    category_id: null,
    subcategory_id: null,
    tags: [],
    parts: [],
    ...over,
  }) as api.FinanceTransaction;
const context: Context = {
  accounts: new Map([["a", "Conta"]]),
  categories: [],
  subcategories: [],
  people: NO_PEOPLE,
  links: new Map(),
  boxed: new Set(),
};
const table = (hidden: boolean, hints: Map<string, Hint> | null = null) =>
  renderToStaticMarkup(
    <EntryTable
      items={[tx({})]}
      columns={["others", "name", "total"]}
      sort={{ id: "total", down: true }}
      onSort={run}
      context={context}
      hidden={hidden}
      busy={false}
      marked={new Set(["x"])}
      onMark={run}
      onMarkAll={run}
      onOpen={run}
      onEdit={run}
      hints={hints}
      onRemind={vi.fn()}
      onAccept={run}
    />,
  );

describe("tabela de lançamentos", () => {
  it("mostra as colunas na ordem da pessoa e diz qual ordena", () => {
    const html = table(false);
    const at = ["Terceiros", "Descrição", "Total"].map((label) => html.indexOf(`>${label}<`));
    expect(at.every((place) => place > 0)).toBe(true);
    expect([...at].sort((a, b) => a - b)).toEqual(at);
    expect(html).toContain('aria-sort="descending"');
    expect(html).toMatch(/-R\$\s100,00/);
    expect(html).not.toContain("O app acha que é");
  });

  it("títulos e descrição ficam à vista ao rolar", () => {
    const head = table(false).match(/<th [^>]*>/g) ?? [];
    expect(head.length).toBeGreaterThan(3);
    expect(head.every((cell) => cell.includes("sticky top-0"))).toBe(true);
    expect(table(false)).toContain("sm:sticky sm:left-11");
  });

  it("respeita o olho", () => {
    expect(table(true)).not.toMatch(/300,00|100,00/);
  });

  it("em Para resolver, traz o que o app acha", () => {
    const hint: Hint = { kind: "refund", expense: tx({ description: "Pizzaria" }) };
    expect(table(false, new Map([["x", hint]]))).toContain("Devolução de Pizzaria");
  });
});

describe("aceitar várias sugestões", () => {
  it("liga cada transferência uma vez só e manda as categorias juntas", async () => {
    const transfer = vi.spyOn(api, "linkTransfer").mockResolvedValue({ id: "t" });
    const guesses = vi.spyOn(api, "acceptGuesses").mockResolvedValue(undefined as never);
    const [out, into] = [tx({ id: "o" }), tx({ id: "i", amount: "300.00" })];
    const guess = { transaction_id: "x" } as api.CategoryGuess;
    await acceptHints([
      { item: out, hint: { kind: "transfer", other: into } },
      { item: into, hint: { kind: "transfer", other: out } },
      { item: tx({}), hint: { kind: "category", guess } },
      { item: tx({ id: "y" }), hint: { kind: "category", guess } },
    ]);
    expect(transfer).toHaveBeenCalledTimes(1);
    expect(transfer).toHaveBeenCalledWith("o", "i");
    expect(guesses).toHaveBeenCalledTimes(1);
  });
});

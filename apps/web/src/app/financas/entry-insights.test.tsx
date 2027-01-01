import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { FinanceAccount, FinanceTransaction } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { NO_FILTERS } from "@/lib/transaction-filters";

import { InsightCharts } from "./entry-insights";

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const tx = (id: string, amount: string, day: string, category: string) =>
  ({
    id,
    account_id: "a",
    posted_on: day,
    amount,
    currency: "BRL",
    description: `Loja ${category}`,
    category_id: category,
    subcategory_id: null,
    transfer_id: null,
    reimbursed: "0.00",
    own_share: null,
    parts: [],
  }) as unknown as FinanceTransaction;
const categories = [
  { id: "m", name: "Mercado", kind: "expense", neutral: false },
  { id: "l", name: "Lazer", kind: "expense", neutral: false },
  { id: "i", name: "Investimentos", kind: "expense", neutral: true },
] as FinanceCategory[];
const items = [tx("1", "-150.00", "2026-12-10", "m"), tx("2", "-30.00", "2026-12-12", "l")];
const show = (over: Partial<Parameters<typeof InsightCharts>[0]> = {}) =>
  text(
    <InsightCharts
      items={items}
      before={[
        tx("3", "-60.00", "2026-11-10", "m"),
        tx("4", "-80.00", "2026-11-12", "l"),
        tx("5", "-999.00", "2026-11-30", "m"), // depois do dia de hoje
      ]}
      filters={NO_FILTERS}
      month="2026-12"
      accounts={[{ id: "a", name: "Conta azul", kind: "checking" }] as FinanceAccount[]}
      categories={categories}
      subcategories={[]}
      hidden={false}
      today="2026-12-29"
      onFilter={vi.fn()}
      {...over}
    />,
  );

describe("gráficos do que está na lista", () => {
  it("compara com o mês de antes até o mesmo dia", () => {
    const found = show();
    expect(found).toMatch(/R\$\s180,00/);
    expect(found).toMatch(/R\$\s40,00 a mais que em .*R\$\s140,00\), os dois até o mesmo dia/);
    expect(found).toMatch(/mais subiu: Mercado , \+ ?R\$\s90,00/);
    expect(found).toMatch(/mais caiu: Lazer , - ?R\$\s50,00/);
  });

  it("num mês fechado, vale o mês inteiro", () => {
    expect(show({ today: "2027-01-05" })).not.toContain("até o mesmo dia");
  });

  it("sem o período anterior, só o de agora", () => {
    expect(show({ before: null })).not.toMatch(/a mais que|mais subiu|não tinha antes/);
  });

  it("esconde os valores e também o que subiu e caiu", () => {
    expect(show({ hidden: true })).not.toMatch(/180|140|mais subiu/);
  });

  it("só dinheiro guardado: diz por que não há gráfico", () => {
    expect(show({ items: [tx("9", "-10.00", "2026-12-01", "i")] })).toContain("Nada para somar");
  });
});

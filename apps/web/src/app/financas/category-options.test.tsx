import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FinanceCategory } from "@/lib/finance";

import { CategoryOptions } from "./category-options";

const categories = [
  { id: "m", name: "Mercado", kind: "expense" },
  { id: "s", name: "Salário", kind: "income" },
] as FinanceCategory[];
const html = (props: Omit<Parameters<typeof CategoryOptions>[0], "categories">) =>
  renderToStaticMarkup(<CategoryOptions categories={categories} {...props} />);

describe("categorias de um campo", () => {
  it("sem filtro, os dois tipos; com filtro, só o pedido", () => {
    expect(html({})).toMatch(/Mercado.*Salário/);
    expect(html({ kind: "income" })).not.toContain("Mercado");
    expect(html({ kind: "expense" })).not.toContain("Salário");
  });

  it("a já escolhida continua aparecendo", () => {
    expect(html({ kind: "income", keep: "m" })).toContain("Mercado");
  });

  it("na saída só gastos; na entrada, receitas antes e o gasto como estorno", () => {
    expect(html({ amount: "-10.00" })).not.toContain("Salário");
    expect(html({ amount: "10.00" })).toMatch(/Salário.*Estorno de um gasto.*Mercado/);
  });

  it("caixinha e investimentos vêm à parte, na aplicação e no resgate", () => {
    const rdb = { id: "i", name: "Investimentos", kind: "expense", neutral: true };
    for (const props of [{ amount: "-1.00" }, { amount: "1.00" }, { kind: "income" as const }])
      expect(
        renderToStaticMarkup(
          <CategoryOptions categories={[...categories, rdb as FinanceCategory]} {...props} />,
        ),
      ).toMatch(/Não contam como gasto nem renda.*Investimentos/);
  });
});

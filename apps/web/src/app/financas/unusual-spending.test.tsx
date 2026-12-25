import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { UnusualSpending } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";

import { UnusualList } from "./unusual-spending";

const ITEM: UnusualSpending = {
  id: "a",
  posted_on: "2026-12-05",
  description: "FESTA",
  category_id: "food",
  amount: "900.00",
  usual: "100.00",
  tags: [],
};
const CATEGORIES = [{ id: "food", name: "Alimentação" }] as FinanceCategory[];
const text = (items: UnusualSpending[], hidden = false) =>
  renderToStaticMarkup(
    <UnusualList
      items={items}
      categories={CATEGORIES}
      hidden={hidden}
      onChecked={async () => {}}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("gastos fora do padrão", () => {
  it("diz o gasto, o comum da categoria e como dispensar", () => {
    const shown = text([ITEM]);

    expect(shown).toContain("FESTA: R$ 900,00");
    expect(shown).toContain("05/12/2026 · Alimentação costuma ter gastos de R$ 100,00");
    expect(shown).toContain("Está certo : FESTA");
  });

  it("oculto, não mostra dinheiro; sem nada, não ocupa a tela", () => {
    expect(text([ITEM], true)).not.toContain("R$");
    expect(text([])).toBe("");
  });
});

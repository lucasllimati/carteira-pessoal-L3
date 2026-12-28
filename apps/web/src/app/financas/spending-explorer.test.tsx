import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { FinanceCategory } from "@/lib/finance";

import { SpendingExplorer } from "./spending-explorer";

const data = {
  history: {
    months: ["2026-11", "2026-12"],
    rows: [
      { category_id: "s", values: ["50.00", "100.00"], total: "150.00", average: "75.00" },
      { category_id: null, values: ["0.00", "300.00"], total: "300.00", average: "300.00" },
    ],
  },
  subs: {
    month: [{ category_id: "s", subcategory_id: "f", total: "80.00" }],
    year: [],
  },
  names: new Map([["f", "Farmácia"]]),
};
const text = (props: { start?: string; hidden?: boolean }) =>
  renderToStaticMarkup(
    <SpendingExplorer
      month="2026-12"
      data={data}
      categories={[{ id: "s", name: "Saúde" } as FinanceCategory]}
      hidden={props.hidden ?? false}
      start={props.start}
      onEntries={vi.fn()}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("para onde foi cada real", () => {
  it("abre em todas as categorias do mês", () => {
    expect(text({})).toMatch(
      /Todas as categorias: R\$ 400,00.*Sem categoria R\$ 300,00.*75,\d+%.*Saúde R\$ 100,00.*25,\d+%/,
    );
  });

  it("dentro da categoria, as subcategorias e os 12 meses", () => {
    const shown = text({ start: "s" });
    expect(shown).toMatch(/Saúde: R\$ 100,00.*Farmácia R\$ 80,00.*Sem subcategoria R\$ 20,00/);
    expect(shown).toContain("Saúde, mês a mês");
  });

  it("com valores ocultos, só os nomes", () => {
    const shown = text({ start: "s", hidden: true });
    expect(shown).toContain("Farmácia");
    expect(shown).not.toMatch(/\d+,\d|%|mês a mês/);
  });
});

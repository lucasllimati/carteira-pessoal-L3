import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ClassSlice, Position } from "@/lib/api";
import { assetWhere, classWhere } from "@/lib/where-money";

import { goalText, WhereCard } from "./where-card";

const slice = (over: Partial<ClassSlice>): ClassSlice => ({
  currency: "BRL",
  asset_class: "acoes",
  current_value: "600.00",
  total_cost: "500.00",
  weight_pct: "60.00",
  target_pct: "50.00",
  positions: 2,
  target_gap: "-100.00",
  ...over,
});
const text = (value: string) => value.replace(/\u00a0/g, " ");

describe("classWhere", () => {
  it("ordena pelo peso e leva a meta e a diferença", () => {
    const own = [
      slice({ asset_class: "fiis", weight_pct: "40.00", target_pct: null, target_gap: null }),
      slice({}),
      slice({ asset_class: "etfs", positions: 0 }),
    ];
    const rows = classWhere(own, own);
    expect(rows.map((row) => row.key)).toEqual(["acoes", "fiis"]);
    expect(text(goalText(rows[0].goals[0], rows[0].base, false))).toBe(
      "Meta 50,00% · R$ 100,00 acima",
    );
    expect(rows[1].goals).toEqual([]);
  });

  it("em Tudo, a meta diz de qual moeda é e o peso nela", () => {
    const own = [
      slice({}),
      slice({
        currency: "USD",
        asset_class: "stocks",
        weight_pct: "80.00",
        target_pct: "90.00",
        target_gap: "10.00",
      }),
    ];
    const shown = own.map((c) => ({ ...c, currency: "BRL" as const, target_pct: null }));
    const stocks = classWhere(shown, own).find((row) => row.key === "stocks");
    expect(text(goalText(stocks!.goals[0], stocks!.base, false))).toBe(
      "Meta 90,00% dos dólares (hoje 80,00%) · faltam US$ 10,00",
    );
  });
});

describe("assetWhere", () => {
  it("a meta do ativo é dentro da classe dele", () => {
    const position = {
      ticker: "ITSA4",
      currency: "BRL",
      asset_class: "acoes",
      market_value: "300.00",
      total_cost: "250.00",
      weight_pct: "30.00",
      class_weight_pct: "50.00",
      target_pct: "50.00",
      target_gap: "0.00",
    } as Position;
    const [row] = assetWhere([position], [position]);
    expect(goalText(row.goals[0], row.base, false)).toBe(
      "Meta 50,00% de Ações (hoje 50,00%) · na meta",
    );
  });
});

describe("WhereCard", () => {
  it("com os valores ocultos, nem o traço da meta aparece", () => {
    const own = { positions: [], classes: [slice({})] };
    const html = renderToStaticMarkup(
      <WhereCard {...own} own={own} currency="BRL" hidden={true} />,
    );
    expect(html).not.toContain("bg-ink absolute");
    expect(html).not.toContain("100,00");
  });
});

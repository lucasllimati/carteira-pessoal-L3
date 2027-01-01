import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ClassSlice, Position } from "@/lib/api";
import { assetWhere, classWhere } from "@/lib/where-money";

import { goalText, WhereCard, WhereLine } from "./where-card";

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
    const { distance, detail } = goalText(rows[0].goals[0], rows[0].base);
    expect(text(distance)).toBe("R$ 100,00 acima da meta");
    expect(detail).toBe("Hoje 60,00% · meta 50,00%");
    expect(rows[0].mark).toBe(50);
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
    const shown = own.map((c) => ({
      ...c,
      currency: "BRL" as const,
      target_pct: null,
      weight_pct: "40.00",
    }));
    const stocks = classWhere(shown, own).find((row) => row.key === "stocks");
    const { distance, detail } = goalText(stocks!.goals[0], stocks!.base);
    expect(text(distance)).toBe("Faltam US$ 10,00 para a meta");
    expect(detail).toBe("Hoje 80,00% dos dólares · meta 90,00%");
    // 90% dos dólares, quando 80% deles são 40% da carteira: o traço fica em 45%.
    expect(stocks!.mark).toBe(45);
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
    expect(goalText(row.goals[0], row.base)).toEqual({
      distance: "Na meta",
      detail: "Hoje 50,00% de Ações · meta 50,00%",
    });
  });
});

describe("WhereCard", () => {
  it("na linha, a meta é só o traço e o número; a diferença fica para a caixa", () => {
    const own = { positions: [], classes: [slice({})] };
    const html = renderToStaticMarkup(
      <WhereCard {...own} own={own} currency="BRL" hidden={false} />,
    );
    expect(html).toContain("bg-ink absolute");
    expect(html).toContain(">50%<");
    expect(html).not.toContain("acima");
  });

  it("em Tudo, o número embaixo do traço diz de qual moeda é a meta", () => {
    const own = [slice({}), slice({ currency: "USD", asset_class: "stocks" })];
    const shown = own.map((c) => ({ ...c, currency: "BRL" as const, weight_pct: "30.00" }));
    const html = renderToStaticMarkup(
      <ol>
        {classWhere(shown, own).map((row) => (
          <WhereLine key={row.key} row={row} currency="BRL" hidden={false} />
        ))}
      </ol>,
    );
    expect(html).toContain("50% dos reais");
    expect(html).toContain("50% dos dólares");
  });

  it("com os valores ocultos, nem o traço da meta aparece", () => {
    const own = { positions: [], classes: [slice({})] };
    const html = renderToStaticMarkup(
      <WhereCard {...own} own={own} currency="BRL" hidden={true} />,
    );
    expect(html).not.toContain("bg-ink absolute");
    expect(html).not.toContain("50%");
    expect(html).not.toContain("100,00");
  });
});

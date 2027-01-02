import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { PlanItem } from "@/lib/api";

import { PlanTickers } from "./class-allocation";

vi.mock("./portfolio-provider", () => ({ usePortfolio: () => ({}) }));

function item(over: Partial<PlanItem> = {}): PlanItem {
  return {
    asset_class: "acoes",
    amount: "500.00",
    current_value: "1500.00",
    target_pct: "50.00",
    after_pct: "50.00",
    has_ticker_targets: true,
    tickers: [
      {
        ticker: "BBAS3",
        amount: "500.00",
        current_value: "500.00",
        target_pct: "40.00",
        price: null,
        quantity: null,
      },
    ],
    above_ceiling: [],
    unpriced: [],
    over_asset_limit: [],
    over_class_limit: false,
    ...over,
  };
}

function render(plan: PlanItem) {
  return renderToStaticMarkup(
    <PlanTickers item={plan} currency="BRL" hidden={false} quotes={false} />,
  );
}

describe("PlanTickers: limite por ativo", () => {
  it("diz quem ficou de fora por já ter passado do limite por ativo", () => {
    const html = render(item({ over_asset_limit: ["ITSA4"] }));

    expect(html).toContain("Fora por já ter passado do seu limite por ativo");
    expect(html).toContain("ITSA4.");
    expect(html).toContain("BBAS3");
  });

  it("sem ninguém acima do limite, não fala dele", () => {
    expect(render(item())).not.toContain("limite por ativo");
  });

  it("se todos passaram do limite, o valor fica para a classe e a razão aparece", () => {
    const html = render(item({ tickers: [], over_asset_limit: ["BBAS3", "ITSA4"] }));

    expect(html).toContain("Nenhum ativo com meta pode receber agora: o valor fica para a classe.");
    expect(html).toContain("BBAS3, ITSA4.");
  });

  it("as metas em 0% continuam com a explicação própria", () => {
    const html = render(item({ tickers: [] }));

    expect(html).toContain("As metas dos ativos desta classe estão em 0%");
    expect(html).not.toContain("limite por ativo");
  });
});

describe("PlanTickers: a nota da pessoa", () => {
  it("aparece ao lado de quem tem uma", () => {
    const [ticker] = item().tickers;

    expect(render(item({ tickers: [{ ...ticker, priority: 5 }] }))).toContain("nota 5");
    expect(render(item())).not.toContain("nota ");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { Position, TickerTarget } from "@/lib/api";

import { TickerTargetsForm } from "./ticker-targets-form";

vi.mock("./portfolio-provider", () => ({
  usePortfolio: () => ({ hidden: false, refresh: async () => undefined }),
}));

function position(ticker: string, overrides: Partial<Position> = {}): Position {
  return {
    ticker,
    quantity: "1",
    average_cost: "10",
    total_cost: "10.00",
    currency: "BRL",
    market_price: null,
    market_value: "10.00",
    unrealized_profit: null,
    unrealized_pct: null,
    day_change_pct: null,
    price_vs_average_pct: null,
    quote_as_of: null,
    weight_pct: "10.00",
    asset_class: "acoes",
    cost_pending: false,
    income_received: "0.00",
    total_return: null,
    total_return_pct: null,
    day_change: null,
    ceiling_price: null,
    ceiling_gap_pct: null,
    bazin_ceiling: null,
    recurring_per_share: null,
    months_held: null,
    class_weight_pct: "50.00",
    target_pct: null,
    target_gap: null,
    ...overrides,
  };
}

function render(positions: Position[], targets: TickerTarget[] = []) {
  return renderToStaticMarkup(
    <TickerTargetsForm
      currency="BRL"
      assetClass="acoes"
      positions={positions}
      targets={targets}
      onSaved={() => undefined}
    />,
  );
}

describe("TickerTargetsForm: distribuir automaticamente", () => {
  it("oferece dividir igualmente e pelo valor atual, ainda sem nada preenchido nem salvo", () => {
    const html = render([position("BBAS3"), position("ITSA4")]);

    expect(html).toContain("Distribuir automaticamente");
    expect(html).toContain("Dividir igualmente");
    expect(html).toContain("Pelo valor atual");
    expect(html).not.toContain("Desfazer");
    expect(html).toContain("Preencha a meta de pelo menos um ativo.");
  });

  it("os botões não enviam o formulário", () => {
    const html = render([position("BBAS3")]);
    const buttons = html.match(/<button[^>]*>/g) ?? [];

    expect(buttons.filter((tag) => tag.includes('type="button"'))).toHaveLength(2);
    expect(buttons.filter((tag) => tag.includes('type="submit"'))).toHaveLength(1);
  });

  it("sem valor nas posições, só a divisão igual aparece", () => {
    const html = render(
      [],
      [{ currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "100.00" }],
    );

    expect(html).toContain("Dividir igualmente");
    expect(html).not.toContain("Pelo valor atual");
  });

  it("posição sem cotação e sem custo não dá peso: só a divisão igual aparece", () => {
    const html = render([position("BBAS3", { market_value: null, total_cost: "0.00" })]);

    expect(html).toContain("Dividir igualmente");
    expect(html).not.toContain("Pelo valor atual");
  });

  it("o aviso fica numa região de status própria, escondida enquanto não há o que dizer", () => {
    const html = render([position("BBAS3")]);

    expect(html).toMatch(/<p role="status" class="sr-only"><\/p>/);
  });

  it("classe sem ativo nenhum não mostra os botões", () => {
    const html = render([]);

    expect(html).not.toContain("Distribuir automaticamente");
    expect(html).not.toContain("Dividir igualmente");
  });
});

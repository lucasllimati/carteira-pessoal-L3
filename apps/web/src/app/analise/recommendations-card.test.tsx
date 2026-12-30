import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Position } from "@/lib/api";
import type { Limits } from "@/lib/concentration";

import { RecommendationsCard } from "./recommendations-card";

function position(ticker: string, over: Partial<Position> = {}): Position {
  return {
    ticker,
    quantity: "10",
    average_cost: "10",
    total_cost: "100.00",
    currency: "BRL",
    market_price: "10",
    market_value: "100.00",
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
    target_pct: "10.00",
    target_gap: "100.00",
    ...over,
  } as Position;
}

const NO_LIMIT: Limits = { asset: null, class: null };

function render(items: Position[], limits: Limits = NO_LIMIT, only?: ReadonlySet<string>) {
  return renderToStaticMarkup(
    <RecommendationsCard
      positions={items}
      classes={[]}
      hidden={false}
      quotes
      limits={limits}
      only={only}
    />,
  );
}

describe("RecommendationsCard: limite por ativo", () => {
  const items = [
    position("BIG", { weight_pct: "30.00", target_gap: "900.00" }),
    position("SMALL", { weight_pct: "5.00", target_gap: "100.00" }),
  ];

  it("sem limite, recomenda os dois e não fala de limite", () => {
    const html = render(items);

    expect(html).toContain("BIG");
    expect(html).toContain("SMALL");
    expect(html).not.toContain("de fora por passar do limite");
  });

  it("quem passou do limite sai da lista e a nota diz quem e por quê", () => {
    const html = render(items, { asset: "25", class: null });

    expect(html).toContain("SMALL");
    expect(html).not.toContain('<span class="font-semibold">BIG</span>');
    expect(html).toContain("1 ativo ficou de fora por passar do limite por ativo (25%): BIG.");
  });

  it("dois ativos barrados vão no plural", () => {
    const html = render(
      [position("AAA", { weight_pct: "40.00" }), position("BBB", { weight_pct: "35.00" })],
      { asset: "25", class: null },
    );

    expect(html).toContain(
      "2 ativos ficaram de fora por passar do limite por ativo (25%): AAA, BBB.",
    );
  });

  it("traz sempre o aviso de que não é recomendação de compra", () => {
    expect(render(items)).toContain("Não é recomendação de compra");
    expect(render([position("X", { target_pct: null })])).toContain("Não é recomendação de compra");
  });
});

describe("RecommendationsCard: a sugestão vem antes da lista", () => {
  it("diz em quem falta mais, quem vem depois e o total, com a lista fechada", () => {
    const html = render([
      position("AAA", { target_gap: "900.00" }),
      position("BBB", { target_gap: "100.00" }),
    ]);

    expect(html).toContain("Mais longe da meta");
    expect(html).toContain("; depois, BBB");
    expect(html).toContain("1.000,00");
    expect(html.indexOf("Mais longe da meta")).toBeLessThan(html.indexOf("<details"));
    expect(html).not.toMatch(/<details[^>]* open/);
  });
});

describe("RecommendationsCard: busca por ativo", () => {
  const items = [
    position("BIG", { weight_pct: "30.00", target_gap: "900.00" }),
    position("SMALL", { weight_pct: "5.00", target_gap: "100.00" }),
  ];

  it("mostra só os códigos da busca", () => {
    const html = render(items, NO_LIMIT, new Set(["SMALL"]));

    expect(html).toContain('<span class="font-semibold">SMALL</span>');
    expect(html).not.toContain('<span class="font-semibold">BIG</span>');
  });

  it("a nota de limite também segue a busca", () => {
    const limits: Limits = { asset: "25", class: null };

    expect(render(items, limits, new Set(["BIG"]))).toContain("BIG.");
    expect(render(items, limits, new Set(["SMALL"]))).not.toContain("de fora por passar");
  });

  it("busca sem nenhum ativo a comprar diz que é da busca, e não que a carteira está em dia", () => {
    const html = render(items, NO_LIMIT, new Set(["OUTRO"]));

    expect(html).toContain("Nenhum ativo da busca está abaixo da meta");
  });
});

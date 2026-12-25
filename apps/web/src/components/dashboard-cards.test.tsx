import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Position, WatchItem } from "@/lib/api";
import type { Limits } from "@/lib/concentration";

import { TopOpportunitiesCard, TopRecommendationsCard } from "./dashboard-cards";

function position(ticker: string, over: Partial<Position> = {}): Position {
  return {
    ticker,
    quantity: "10",
    average_cost: "10",
    total_cost: "100.00",
    currency: "BRL",
    market_price: "9",
    market_value: "90.00",
    unrealized_profit: null,
    unrealized_pct: null,
    day_change_pct: null,
    price_vs_average_pct: "-10.00",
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
const NO_WATCH: WatchItem[] = [];

describe("TopOpportunitiesCard", () => {
  it("mostra o aviso de que não é recomendação e o alerta de limite só de quem passou", () => {
    const html = renderToStaticMarkup(
      <TopOpportunitiesCard
        positions={[position("BIG", { weight_pct: "30.00" }), position("SMALL")]}
        watch={NO_WATCH}
        currency="BRL"
        hidden={false}
        quotes
        limits={{ asset: "25", class: null }}
      />,
    );

    expect(html).toContain("Não é recomendação de compra");
    expect(html.match(/Já passou do seu limite por ativo/g)).toHaveLength(1);
  });

  it("sem cotações ligadas, não promete nada: só pede para ligar", () => {
    const html = renderToStaticMarkup(
      <TopOpportunitiesCard
        positions={[position("SMALL")]}
        watch={NO_WATCH}
        currency="BRL"
        hidden={false}
        quotes={false}
        limits={NO_LIMIT}
      />,
    );

    expect(html).toContain("Ligue as cotações");
    expect(html).not.toContain("Não é recomendação de compra");
  });
});

describe("TopRecommendationsCard", () => {
  const items = [
    position("BIG", { weight_pct: "30.00", target_gap: "900.00" }),
    position("SMALL", { weight_pct: "5.00", target_gap: "100.00" }),
  ];

  it("deixa de fora quem passou do limite por ativo e diz quem foi", () => {
    const html = renderToStaticMarkup(
      <TopRecommendationsCard
        positions={items}
        classes={[]}
        hidden={false}
        limits={{ asset: "25", class: null }}
      />,
    );

    expect(html).toContain("1 ativo ficou de fora por passar do limite por ativo: BIG.");
    expect(html).toContain("Não é recomendação de compra");
  });

  it("sem metas, não mostra o aviso (não há lista)", () => {
    const html = renderToStaticMarkup(
      <TopRecommendationsCard
        positions={[position("X", { target_pct: null })]}
        classes={[]}
        hidden={false}
        limits={NO_LIMIT}
      />,
    );

    expect(html).toContain("Defina o peso-alvo");
    expect(html).not.toContain("Não é recomendação de compra");
  });
});

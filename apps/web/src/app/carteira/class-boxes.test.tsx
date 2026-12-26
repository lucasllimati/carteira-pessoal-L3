import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { AssetPriceTrend, Holding, Position } from "@/lib/api";

import { ClassBoxes } from "./class-boxes";
import { PriceChanges } from "./price-changes";

const resource = vi.hoisted(() => ({ state: { kind: "loading" } as unknown }));
vi.mock("@/components/use-resource", () => ({
  useResource: () => ({ state: resource.state, reload: async () => undefined }),
}));
vi.mock("@/components/use-concentration-limits", () => ({
  useConcentrationLimits: () => ({ asset: null, class: null }),
}));

const ITSA4: Position = {
  ticker: "ITSA4",
  name: "Itaúsa",
  quantity: "100",
  average_cost: "10.00",
  total_cost: "1000.00",
  currency: "BRL",
  market_price: "12.00",
  market_value: "1200.00",
  unrealized_profit: "200.00",
  unrealized_pct: "20.00",
  day_change_pct: "0.50",
  price_vs_average_pct: "20.00",
  quote_as_of: null,
  weight_pct: "60.00",
  asset_class: "acoes",
  brokers: ["Inter"],
  cost_pending: false,
  income_received: "50.00",
  total_return: "250.00",
  total_return_pct: "25.00",
  day_change: "6.00",
  ceiling_price: null,
  ceiling_gap_pct: null,
  bazin_ceiling: null,
  recurring_per_share: null,
  months_held: null,
  class_weight_pct: "100.00",
  target_pct: "100.00",
  target_gap: "80.00",
};

const CDB = {
  id: "1",
  name: "CDB Banco",
  asset_class: "renda_fixa",
  currency: "BRL",
  institution: "Inter",
  is_emergency_reserve: false,
  current_value: "800.00",
  deposits: "700.00",
  withdrawals: "0.00",
  yield_amount: "100.00",
  yield_pct: "14.29",
  closed: false,
  incomplete: false,
  rate_label: "110% do CDI",
} as Holding;

const TREND: AssetPriceTrend = {
  ticker: "ITSA4",
  last_close: "11.9",
  last_date: "2026-12-23",
  changes: [
    { days: 30, change_pct: "3.10", since: "2026-11-24", unavailable: null },
    { days: 365, change_pct: null, since: null, unavailable: "possible_split" },
  ],
  points: [
    { date: "2026-12-22", close: "11" },
    { date: "2026-12-23", close: "11.9" },
  ],
};

function render(extra: Partial<Parameters<typeof ClassBoxes>[0]> = {}) {
  return renderToStaticMarkup(
    <ClassBoxes
      positions={[ITSA4]}
      holdings={[CDB]}
      classes={[]}
      currency="BRL"
      assetClass={null}
      search=""
      netWorth="2000.00"
      showMarket
      hidden={false}
      email="ana@example.com"
      {...extra}
    />,
  ).replaceAll("\u00a0", " ");
}

beforeEach(() => {
  resource.state = {
    kind: "ready",
    data: { currency: "BRL", quotes_requested: true, days: 30, items: [TREND] },
  };
});

describe("ClassBoxes", () => {
  it("uma caixa por classe, com total, peso e renda fixa junto", () => {
    const html = render();

    expect(html).toContain("Ações");
    expect(html).toContain("Renda fixa");
    expect(html).toContain("% dos reais</dt>");
    expect(html).toContain("60,00%");
    expect(html).toContain("40,00%");
    expect(html).toContain("110% do CDI");
  });

  it("em Tudo, o aviso do Comprar? sai só na última parte", () => {
    expect(render({ disclaimer: false })).not.toContain("Não é recomendação de compra");
  });

  it("mostra as colunas pedidas, o gráfico pequeno e o aviso", () => {
    const html = render();

    for (const label of ["Preço médio", "Preço atual", "30 dias", "Variação", "Rentabilidade"]) {
      expect(html).toContain(label);
    }
    for (const label of ["% na classe", "% dos reais", "Peso-alvo", "Comprar?", "Corretora"]) {
      expect(html).toContain(label);
    }
    expect(html).toContain("<polyline");
    expect(html).toContain('aria-label="ITSA4 em 30 dias: +3,10%"');
    expect(html).toContain("Não é recomendação de compra");
    expect(html).toContain('aria-sort="ascending"');
  });

  it("sem cotações, tira as colunas de preço e continua com o resto", () => {
    const unpriced = {
      ...ITSA4,
      market_price: null,
      market_value: null,
      unrealized_profit: null,
      total_return: null,
      day_change: null,
    };
    const html = render({ showMarket: false, positions: [unpriced] });

    expect(html).not.toContain("Preço atual");
    // Sobra só a da renda fixa, que não depende de cotação.
    expect(html.match(/>Rentabilidade</g)).toHaveLength(1);
    expect(html).not.toContain(">Variação<");
    expect(html).not.toContain("Período do gráfico");
    expect(html).toContain("Preço médio");
  });

  it("com os valores ocultos, nenhum valor da pessoa aparece", () => {
    const html = render({ hidden: true });

    for (const value of [
      "1.200,00",
      "1.000,00",
      "800,00",
      "700,00",
      "50,00",
      "200,00",
      "25,00%",
      "60,00%",
      "40,00%",
    ]) {
      expect(html).not.toContain(`${value.endsWith("%") ? "" : "R$ "}${value}`);
    }
  });

  it("o cabeçalho traz os totais da classe e a distância da meta", () => {
    const html = render({
      classes: [
        {
          currency: "BRL",
          asset_class: "acoes",
          current_value: "1200.00",
          total_cost: "1000.00",
          weight_pct: "60.00",
          target_pct: "70.00",
          positions: 1,
          target_gap: "200.00",
        },
      ],
    });

    expect(html).toContain("% dos reais / meta");
    expect(html).toContain("faltam R$ 200,00");
    expect(html).toContain("hoje +0,50%");
    expect(html).toContain("+25,00%");
    expect(html).toContain("Recolher todas");
  });

  it("recolhida, fica só o cabeçalho; na busca, abre para mostrar o que achou", () => {
    vi.stubGlobal("localStorage", { getItem: () => '["acoes"]', setItem: () => undefined });
    const html = render();
    expect(html).toContain('aria-expanded="false" aria-controls="lista-BRL-acoes"');
    expect(html).toContain('id="lista-BRL-acoes" hidden=""');
    expect(html).not.toContain("Preço médio");
    expect(html).toContain("CDB Banco");

    const found = render({ search: "itsa" });
    expect(found).toContain("Preço médio");
    expect(found).not.toContain("aria-expanded");
    vi.unstubAllGlobals();
  });

  it("avisa quando os gráficos falham e não mostra os de outra moeda", () => {
    resource.state = { kind: "error", message: "x", offline: false };
    expect(render()).toContain("Os gráficos de preço não carregaram agora");
    resource.state = {
      kind: "ready",
      data: { currency: "USD", quotes_requested: true, days: 30, items: [TREND] },
    };
    expect(render()).not.toContain("<polyline");
  });

  it("dá para mover sem arrastar, e as pontas não passam do limite", () => {
    const html = render();

    expect(html).toContain('aria-label="Mover Ações para baixo"');
    expect(html).toMatch(/disabled="" aria-label="Mover Ações para cima"/);
    expect(html).toMatch(/disabled="" aria-label="Mover Renda fixa para baixo"/);
  });
});

describe("PriceChanges", () => {
  it("lista os períodos e explica o que não tem número", () => {
    const html = renderToStaticMarkup(<PriceChanges position={ITSA4} trend={TREND} days={30} />);

    expect(html).toContain("+0,50%");
    expect(html).toContain("+3,10%");
    expect(html).toContain("12 meses");
    expect(html).toContain("possível desdobramento no período");
    expect(html).toContain("sem os proventos");
  });

  it("sem histórico, diz que não está disponível", () => {
    const html = renderToStaticMarkup(<PriceChanges position={ITSA4} trend={null} days={30} />);

    expect(html).toContain("não está disponível agora");
  });
});

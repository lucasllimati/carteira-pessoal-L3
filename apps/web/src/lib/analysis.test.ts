import { describe, expect, it } from "vitest";

import {
  buyRecommendations,
  heldBackByLimit,
  homeOpportunities,
  compareDecimal,
  dayNumber,
  labelIndexes,
  lastMonths,
  monthEnds,
  opportunities,
  pointAt,
  rankings,
} from "./analysis";
import type { Position, ValuePoint, WatchItem } from "./api";

function position(ticker: string, overrides: Partial<Position> = {}): Position {
  return {
    ticker,
    quantity: "1",
    average_cost: "10",
    total_cost: "10.00",
    currency: "BRL",
    market_price: null,
    market_value: null,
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

function watch(ticker: string, overrides: Partial<WatchItem> = {}): WatchItem {
  return {
    ticker,
    currency: "BRL",
    asset_class: "acoes",
    ceiling_price: null,
    max_price_to_book: null,
    priority: null,
    note: null,
    market_price: null,
    quote_as_of: null,
    day_change_pct: null,
    ceiling_gap_pct: null,
    ...overrides,
  };
}

describe("compareDecimal", () => {
  it("compara strings decimais exatamente, com sinal e casas diferentes", () => {
    expect(compareDecimal("10.5", "10.49")).toBeGreaterThan(0);
    expect(compareDecimal("-0.01", "0")).toBeLessThan(0);
    expect(compareDecimal("100", "100.00")).toBe(0);
    expect(compareDecimal("0.30000000000000001", "0.3")).toBeGreaterThan(0);
  });
});

describe("rankings", () => {
  const positions = [
    position("A", { total_cost: "500.00", market_value: "400.00", unrealized_profit: "-100.00" }),
    position("B", { total_cost: "900.00", market_value: "1200.00", unrealized_profit: "300.00" }),
    position("C", { total_cost: "100.00", day_change_pct: "-3.10", income_received: "12.00" }),
    position("D", { total_cost: "100.00", day_change_pct: "1.00", weight_pct: "40.00" }),
  ];

  it("ordena do maior para o menor e limita a quantidade", () => {
    expect(rankings(positions, "invested", 2).map((r) => r.ticker)).toEqual(["B", "A"]);
    expect(rankings(positions, "weight").map((r) => r.ticker)[0]).toBe("D");
  });

  it("valor de mercado usa o custo quando falta a cotação", () => {
    expect(rankings(positions, "market").map((r) => [r.ticker, r.value])).toEqual([
      ["B", "1200.00"],
      ["A", "400.00"],
      ["C", "100.00"],
      ["D", "100.00"],
    ]);
  });

  it("prejuízo e quedas trazem só os negativos, do pior para o melhor", () => {
    expect(rankings(positions, "loss").map((r) => r.ticker)).toEqual(["A"]);
    expect(rankings(positions, "drop").map((r) => [r.ticker, r.value])).toEqual([["C", "-3.10"]]);
  });

  it("proventos trazem só quem recebeu", () => {
    expect(rankings(positions, "income").map((r) => r.ticker)).toEqual(["C"]);
  });
});

describe("opportunities", () => {
  it("junta carteira e acompanhamento, com quem está abaixo do teto primeiro", () => {
    const rows = opportunities(
      [
        position("ABOVE", {
          market_price: "12",
          price_vs_average_pct: "-20.00",
          ceiling_gap_pct: "-5.00",
        }),
        position("NEAR", { market_price: "10.3", price_vs_average_pct: "3.00" }),
        position("CHEAP", {
          market_price: "9",
          price_vs_average_pct: "-10.00",
          ceiling_gap_pct: "10.00",
        }),
        position("NOQUOTE"),
      ],
      [watch("WEGE3", { market_price: "40.00", ceiling_gap_pct: "20.00" })],
    );

    // Abaixo do teto primeiro, do mais folgado (WEGE3, 20%) ao mais apertado (CHEAP, 10%).
    expect(rows.map((row) => [row.ticker, row.source, row.tags])).toEqual([
      ["WEGE3", "acompanhamento", ["below_ceiling"]],
      ["CHEAP", "carteira", ["below_average", "below_ceiling"]],
      ["ABOVE", "carteira", ["below_average", "above_ceiling"]],
      ["NEAR", "carteira", ["near_average"]],
    ]);
  });

  it("o preço médio não ordena a lista: sem teto, a ordem é a do código", () => {
    const rows = opportunities(
      [
        position("ZZZ", { market_price: "9", price_vs_average_pct: "-40.00" }),
        position("AAA", { market_price: "11", price_vs_average_pct: "10.00" }),
      ],
      [],
    );

    expect(rows.map((row) => row.ticker)).toEqual(["AAA", "ZZZ"]);
  });

  it("marca quem já passou do limite por ativo, com o peso", () => {
    const rows = opportunities(
      [
        position("BIG", { market_price: "9", weight_pct: "30.00" }),
        position("SMALL", { market_price: "9", weight_pct: "5.00" }),
      ],
      [watch("WEGE3", { market_price: "40.00" })],
      { asset: "25", class: null },
    );

    expect(rows.map((row) => [row.ticker, row.weight, row.overLimit])).toEqual([
      ["BIG", "30.00", true],
      ["SMALL", "5.00", false],
      ["WEGE3", null, false],
    ]);
  });
});

describe("opportunities: preço médio e teto", () => {
  it("leva o PM e o teto da carteira, e só o teto de quem é acompanhado", () => {
    const rows = opportunities(
      [position("HELD", { market_price: "10", average_cost: "9.50", ceiling_price: "11.00" })],
      [watch("WEGE3", { market_price: "40.00", ceiling_price: "45.00" })],
    );
    const held = rows.find((row) => row.ticker === "HELD");
    const watched = rows.find((row) => row.ticker === "WEGE3");

    expect([held?.averageCost, held?.ceilingPrice]).toEqual(["9.50", "11.00"]);
    expect([watched?.averageCost, watched?.ceilingPrice]).toEqual([null, "45.00"]);
  });

  it("leva o dia da cotação também de quem é só acompanhado", () => {
    const [row] = opportunities(
      [],
      [watch("WEGE3", { market_price: "40.00", quote_as_of: "2026-12-01T18:00:00Z" })],
    );

    expect(row.quotedOn).toBe("2026-12-01T18:00:00Z");
  });

  it("sem teto definido, o teto é null", () => {
    const [row] = opportunities(
      [position("HELD", { market_price: "10", ceiling_price: null })],
      [],
    );

    expect(row.ceilingPrice).toBeNull();
  });
});

describe("homeOpportunities", () => {
  const rows = [
    position("ABOVE", {
      market_price: "12",
      price_vs_average_pct: "-20.00",
      ceiling_gap_pct: "-5.00",
      weight_pct: "30.00",
    }),
    position("NEAR", { market_price: "10.3", price_vs_average_pct: "3.00", weight_pct: "5.00" }),
    position("CHEAP", {
      market_price: "9",
      price_vs_average_pct: "-10.00",
      ceiling_gap_pct: "10.00",
      weight_pct: "8.00",
    }),
    position("UP", { market_price: "15", price_vs_average_pct: "25.00", weight_pct: "4.00" }),
  ];

  it("só traz quem está abaixo do preço médio ou do teto", () => {
    const result = homeOpportunities(rows, [], { asset: null, class: null });

    expect(result.map((row) => row.ticker)).toEqual(["CHEAP", "ABOVE"]);
  });

  it("mostra o peso e avisa quem já passou do limite por ativo", () => {
    const result = homeOpportunities(rows, [], { asset: "25", class: null });

    expect(result.map((row) => [row.ticker, row.weight, row.overLimit])).toEqual([
      ["CHEAP", "8.00", false],
      ["ABOVE", "30.00", true],
    ]);
  });

  it("um ativo acompanhado abaixo do teto entra, sem peso", () => {
    const result = homeOpportunities(
      [],
      [watch("WEGE3", { market_price: "40.00", ceiling_gap_pct: "20.00" })],
      { asset: "25", class: null },
    );

    expect(result.map((row) => [row.ticker, row.weight, row.overLimit])).toEqual([
      ["WEGE3", null, false],
    ]);
  });
});

describe("buyRecommendations e o limite por ativo", () => {
  const rows = [
    position("BIG", { target_gap: "900.00", weight_pct: "30.00" }),
    position("SMALL", { target_gap: "100.00", weight_pct: "5.00" }),
  ];

  it("quem já passou do limite por ativo não é recomendado", () => {
    const result = buyRecommendations(rows, [], { asset: "25", class: null });

    expect(result.map((row) => row.ticker)).toEqual(["SMALL"]);
  });

  it("heldBackByLimit diz quem ficou de fora por isso, e só quem seria recomendado", () => {
    const withFull = [...rows, position("FULL", { target_gap: "-10.00", weight_pct: "50.00" })];

    expect(heldBackByLimit(withFull, [], { asset: "25", class: null })).toEqual(["BIG"]);
    expect(heldBackByLimit(withFull, [], { asset: null, class: null })).toEqual([]);
  });

  it("sem limite escolhido, a recomendação é a de antes", () => {
    expect(buyRecommendations(rows).map((row) => row.ticker)).toEqual(["BIG", "SMALL"]);
  });
});

describe("buyRecommendations", () => {
  it("traz quem falta para a meta e não passou do teto, pelo que falta", () => {
    const rows = buyRecommendations([
      position("SMALL", { target_gap: "50.00" }),
      position("BIG", {
        target_gap: "300.00",
        price_vs_average_pct: "-2.00",
        ceiling_gap_pct: "1.00",
      }),
      position("OVER", { target_gap: "500.00", ceiling_gap_pct: "-3.00" }),
      position("FULL", { target_gap: "-10.00" }),
      position("NONE"),
    ]);

    expect(rows.map((row) => [row.ticker, row.tags])).toEqual([
      ["BIG", ["below_average", "below_ceiling"]],
      ["SMALL", []],
    ]);
  });
  it("deixa de fora a classe que já está na meta ou acima, como o plano de aporte", () => {
    const fiis = (ticker: string, gap: string) =>
      position(ticker, { asset_class: "fiis", target_gap: gap });
    const classes = [
      { currency: "BRL", asset_class: "acoes", target_pct: "60.00", target_gap: "800.00" },
      { currency: "BRL", asset_class: "fiis", target_pct: "40.00", target_gap: "-200.00" },
    ] as const;
    const rows = buyRecommendations(
      [position("ITSA4", { target_gap: "100.00" }), fiis("HGLG11", "900.00")],
      classes,
    );
    expect(rows.map((row) => row.ticker)).toEqual(["ITSA4"]);
  });

  it("sem meta na classe, segue só a meta do ativo", () => {
    const rows = buyRecommendations(
      [position("ITSA4", { target_gap: "100.00" })],
      [{ currency: "BRL", asset_class: "acoes", target_pct: null, target_gap: null }],
    );
    expect(rows.map((row) => row.ticker)).toEqual(["ITSA4"]);
  });
});

describe("lastMonths", () => {
  const point = (date: string): ValuePoint => ({
    date,
    invested: "1.00",
    market_value: "1.00",
    income: "0.00",
    without_price: 0,
    gain: "0.00",
    gain_pct: "0.00",
    contributed: "1.00",
  });
  const points = [
    "2025-03-31",
    "2025-04-30",
    "2025-05-31",
    "2026-02-28",
    "2026-03-31",
    "2026-04-02",
  ].map(point);

  it("guarda os 12 fins de mês antes de hoje e o ponto de hoje", () => {
    expect(lastMonths(points, 12).map((p) => p.date)).toEqual([
      "2025-04-30",
      "2025-05-31",
      "2026-02-28",
      "2026-03-31",
      "2026-04-02",
    ]);
  });

  it("sem limite devolve tudo", () => {
    expect(lastMonths(points, null)).toHaveLength(6);
  });
});

describe("monthEnds", () => {
  const point = (date: string): ValuePoint => ({
    date,
    invested: "1.00",
    market_value: "1.00",
    income: "0.00",
    without_price: 0,
    gain: "0.00",
    gain_pct: "0.00",
    contributed: "1.00",
  });

  it("fica com o último ponto de cada mês e com o de hoje", () => {
    const days = ["2026-01-29", "2026-01-30", "2026-02-26", "2026-02-27", "2026-03-02"];

    expect(monthEnds(days.map(point)).map((p) => p.date)).toEqual([
      "2026-01-30",
      "2026-02-27",
      "2026-03-02",
    ]);
  });

  it("série vazia continua vazia", () => {
    expect(monthEnds([])).toEqual([]);
  });
});

describe("pointAt", () => {
  const days = ["2026-01-05", "2026-01-06", "2026-01-07", "2026-02-06"].map(dayNumber);

  it("leva a posição do mouse à data mais próxima (eixo por data, não por índice)", () => {
    expect(pointAt(0, days)).toBe(0);
    expect(pointAt(0.5, days)).toBe(2); // meio do eixo = 21/01: o mais perto é 07/01
    expect(pointAt(0.9, days)).toBe(3);
    expect(pointAt(-0.2, days)).toBe(0);
    expect(pointAt(1.3, days)).toBe(3);
    expect(pointAt(0.5, [days[0]])).toBe(0);
  });
});

describe("labelIndexes", () => {
  it("espalha poucos rótulos por data e sempre mostra o último ponto", () => {
    const weekly = Array.from({ length: 100 }, (_, i) => i * 7);
    const daily = Array.from({ length: 50 }, (_, i) => 700 + i);
    const days = [...weekly, ...daily];

    const labels = labelIndexes(days, 4);

    expect(labels[0]).toBe(0);
    expect(labels.at(-1)).toBe(days.length - 1);
    expect(labels.length).toBe(4);
    expect(labelIndexes([0, 1, 2], 4)).toEqual([0, 1, 2]);
    expect(labelIndexes([], 4)).toEqual([]);
  });
});

describe("lastMonths com pontos diários", () => {
  const point = (date: string): ValuePoint => ({
    date,
    invested: "1.00",
    market_value: "1.00",
    income: "0.00",
    without_price: 0,
    gain: "0.00",
    gain_pct: "0.00",
    contributed: "1.00",
  });

  it("corta no mesmo dia, N meses antes", () => {
    const days = ["2025-11-21", "2025-11-24", "2025-11-25", "2026-11-24"].map(point);

    expect(lastMonths(days, 12).map((p) => p.date)).toEqual([
      "2025-11-24",
      "2025-11-25",
      "2026-11-24",
    ]);
  });

  it("dia que não existe no mês de início cai no último dia dele", () => {
    const days = ["2026-02-27", "2026-02-28", "2026-03-02", "2026-03-31"].map(point);

    expect(lastMonths(days, 1).map((p) => p.date)).toEqual([
      "2026-02-28",
      "2026-03-02",
      "2026-03-31",
    ]);
  });
});

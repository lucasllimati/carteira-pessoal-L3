import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { buyRecommendations } from "./analysis";
import type { AssetPriceTrend, ClassSlice, Holding, Position } from "./api";
import {
  type BoxRow,
  boxTotals,
  brokersText,
  buyHint,
  classBoxes,
  investedIn,
  loadClassOrder,
  loadClosedClasses,
  moveClass,
  nextSort,
  saveClassOrder,
  saveClosedClasses,
  sortRows,
  sortedClasses,
} from "./class-boxes";

const NO_LIMIT = { asset: null, class: null };

function position(ticker: string, extra: Partial<Position> = {}): Position {
  return {
    ticker,
    quantity: "1",
    average_cost: "10.00",
    total_cost: "100.00",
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
    ...extra,
  };
}

function holding(name: string, extra: Partial<Holding> = {}): Holding {
  return {
    id: name,
    name,
    asset_class: "renda_fixa",
    currency: "BRL",
    institution: null,
    is_emergency_reserve: false,
    imported: false,
    current_value: "300.00",
    deposits: "250.00",
    withdrawals: "0.00",
    yield_amount: "50.00",
    yield_pct: "20.00",
    as_of: null,
    closed: false,
    entries: 1,
    incomplete: false,
    maturity_date: null,
    rate_label: null,
    ...extra,
  };
}

const slice = (extra: Partial<ClassSlice> = {}): ClassSlice => ({
  currency: "BRL",
  asset_class: "acoes",
  current_value: "100.00",
  total_cost: "100.00",
  weight_pct: "10.00",
  target_pct: null,
  positions: 1,
  target_gap: null,
  ...extra,
});

const trend = (ticker: string, pct: string | null): AssetPriceTrend => ({
  ticker,
  last_close: "10",
  last_date: "2026-12-23",
  changes: [{ days: 30, change_pct: pct, since: "2026-11-24", unavailable: null }],
  points: [],
});

const row = (p: Position, pct: string | null = null): BoxRow => ({
  position: p,
  trend: pct === null ? null : trend(p.ticker, pct),
  buy: buyHint(p, [], NO_LIMIT),
});
const names = (rows: BoxRow[]) => rows.map((r) => r.position.ticker);

describe("classBoxes", () => {
  const base = {
    currency: "BRL" as const,
    netWorth: "1000.00",
    order: [],
    limits: NO_LIMIT,
    trends: new Map<string, AssetPriceTrend>(),
  };

  it("uma caixa por classe com bolsa e renda fixa, somadas sobre a carteira inteira", () => {
    const boxes = classBoxes({
      ...base,
      positions: [
        position("ITSA4", { market_value: "150.00" }),
        position("BBAS3"),
        position("MXRF11", { asset_class: "fiis" }),
      ],
      holdings: [holding("CDB")],
    });

    expect(boxes.map((b) => b.assetClass)).toEqual(["acoes", "fiis", "renda_fixa"]);
    // ITSA4 pela cotação, BBAS3 pelo custo (sem cotação).
    expect(boxes[0]).toMatchObject({ value: "250.00", cost: "200.00", weight: "25.00" });
    expect(boxes[2]).toMatchObject({ value: "300.00", cost: "250.00", weight: "30.00" });
  });

  it("deixa fora a reserva, o encerrado, a outra moeda e o que o filtro tira", () => {
    const holdings = [
      holding("Reserva", { is_emergency_reserve: true }),
      holding("Antigo", { closed: true }),
      holding("Bond", { currency: "USD" }),
      holding("CDB Inter"),
    ];
    const boxes = classBoxes({ ...base, positions: [], holdings });

    expect(boxes.flatMap((b) => b.holdings.map((h) => h.name))).toEqual(["CDB Inter"]);
    expect(classBoxes({ ...base, positions: [], holdings, search: "tesouro" })).toEqual([]);
    expect(classBoxes({ ...base, positions: [], holdings, assetClass: "acoes" })).toEqual([]);
  });

  it("segue a ordem escolhida e, sem total, não inventa o peso", () => {
    const boxes = classBoxes({
      ...base,
      netWorth: null,
      order: ["fiis", "acoes"],
      positions: [position("ITSA4"), position("MXRF11", { asset_class: "fiis" })],
      holdings: [],
    });

    expect(boxes.map((b) => [b.assetClass, b.weight])).toEqual([
      ["fiis", null],
      ["acoes", null],
    ]);
  });

  it("o resgate maior que o aporte não vira custo negativo", () => {
    expect(investedIn({ deposits: "100.00", withdrawals: "130.00" })).toBe("0.00");
    expect(investedIn({ deposits: "100.00", withdrawals: "30.00" })).toBe("70.00");
  });
});

describe("sortRows", () => {
  const rows = [
    row(position("BBAS3", { quantity: "9", unrealized_pct: "-5.00", brokers: ["XP"] }), "1.00"),
    row(position("ITSA4", { quantity: "100", unrealized_pct: "12.00" }), "-3.00"),
    row(position("AURE3", { quantity: "20", brokers: ["Inter"] })),
  ];

  it("compara números como números e deixa quem não tem o dado no fim, nos dois sentidos", () => {
    expect(names(sortRows(rows, { key: "quantity", descending: true }, 30))).toEqual([
      "ITSA4",
      "AURE3",
      "BBAS3",
    ]);
    expect(names(sortRows(rows, { key: "result", descending: true }, 30))).toEqual([
      "ITSA4",
      "BBAS3",
      "AURE3",
    ]);
    expect(names(sortRows(rows, { key: "result", descending: false }, 30))).toEqual([
      "BBAS3",
      "ITSA4",
      "AURE3",
    ]);
  });

  it("ordena pela tendência do período e pela corretora", () => {
    expect(names(sortRows(rows, { key: "trend", descending: true }, 30))[0]).toBe("BBAS3");
    expect(names(sortRows(rows, { key: "broker", descending: false }, 30))).toEqual([
      "AURE3",
      "BBAS3",
      "ITSA4",
    ]);
  });

  it("o cabeçalho começa no maior para número, em A–Z para texto, e inverte no segundo toque", () => {
    const first = nextSort({ key: "ticker", descending: false }, "value");
    expect(first).toEqual({ key: "value", descending: true });
    expect(nextSort(first, "value")).toEqual({ key: "value", descending: false });
    expect(nextSort(first, "broker")).toEqual({ key: "broker", descending: false });
    expect(nextSort({ key: "ticker", descending: false }, "ticker").descending).toBe(true);
  });
});

describe("buyHint", () => {
  const missing = { target_pct: "50.00", target_gap: "80.00" };
  const limits = { asset: "20", class: null };

  it("diz o motivo de cada resposta", () => {
    const reason = (p: Position, classes: ClassSlice[] = []) => buyHint(p, classes, limits).reason;
    expect(reason(position("A"))).toBe("sem peso-alvo");
    expect(reason(position("A", missing))).toBe("abaixo do peso-alvo");
    expect(reason(position("A", { ...missing, target_gap: "-1.00" }))).toBe("já está no peso-alvo");
    expect(reason(position("A", { ...missing, ceiling_gap_pct: "-2.00" }))).toBe(
      "acima do preço teto",
    );
    expect(reason(position("A", { ...missing, weight_pct: "20.01" }))).toBe(
      "passou do seu limite por ativo",
    );
    expect(
      reason(position("A", missing), [slice({ target_pct: "5.00", target_gap: "-1.00" })]),
    ).toBe("a classe já está no peso-alvo");
  });

  it("concorda com Comprar para rebalancear em todos os casos", () => {
    const options = {
      target_gap: [null, "80.00", "0.00", "-1.00"],
      ceiling_gap_pct: [null, "5.00", "-2.00"],
      weight_pct: ["10.00", "20.00", "20.01"],
    };
    const classes = [[], [slice({ target_pct: "5.00", target_gap: "-1.00" })], [slice()]];
    for (const target_gap of options.target_gap)
      for (const ceiling_gap_pct of options.ceiling_gap_pct)
        for (const weight_pct of options.weight_pct)
          for (const list of classes) {
            const p = position("A", { target_gap, ceiling_gap_pct, weight_pct });
            expect(buyHint(p, list, limits).kind === "yes").toBe(
              buyRecommendations([p], list, limits).length === 1,
            );
          }
  });
});

describe("ordem das caixas", () => {
  const saved = new Map<string, string>();
  beforeEach(() => {
    saved.clear();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => saved.get(key) ?? null,
      setItem: (key: string, value: string) => saved.set(key, value),
    });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("move uma caixa para o lugar da outra, para cima e para baixo", () => {
    expect(moveClass(["acoes", "fiis", "etfs"], "etfs", "acoes")).toEqual([
      "etfs",
      "acoes",
      "fiis",
    ]);
    expect(moveClass(["acoes", "fiis", "etfs"], "acoes", "etfs")).toEqual([
      "fiis",
      "etfs",
      "acoes",
    ]);
    expect(moveClass(["acoes", "fiis"], "acoes", "bdrs")).toEqual(["acoes", "fiis"]);
  });

  it("guarda por pessoa e moeda, sem o e-mail na chave", () => {
    saveClassOrder("ana@example.com", "BRL", ["fiis", "acoes"]);

    expect(loadClassOrder("ana@example.com", "BRL").slice(0, 2)).toEqual(["fiis", "acoes"]);
    expect(loadClassOrder("ana@example.com", "USD")[0]).toBe("stocks");
    expect(loadClassOrder("bia@example.com", "BRL")[0]).toBe("acoes");
    expect([...saved.keys()].join()).not.toContain("ana");
  });

  it("lembra as caixas recolhidas, só as classes que existem", () => {
    saveClosedClasses("ana@example.com", "BRL", ["fiis"]);
    expect(loadClosedClasses("ana@example.com", "BRL")).toEqual(["fiis"]);
    expect(loadClosedClasses("bia@example.com", "BRL")).toEqual([]);
    const [key] = [...saved.keys()];
    saved.set(key, '["inventada","acoes"]');
    expect(loadClosedClasses("ana@example.com", "BRL")).toEqual(["acoes"]);
    saved.set(key, "{");
    expect(loadClosedClasses("ana@example.com", "BRL")).toEqual([]);
  });

  it("ignora o que não conhece e o que veio estragado", () => {
    saveClassOrder("ana@example.com", "BRL", ["fiis"]);
    const [key] = [...saved.keys()];
    saved.set(key, '["inventada","fiis","fiis"]');
    expect(loadClassOrder("ana@example.com", "BRL").filter((c) => c === "fiis")).toHaveLength(1);
    expect(loadClassOrder("ana@example.com", "BRL")).not.toContain("inventada");
    saved.set(key, "{");
    expect(loadClassOrder("ana@example.com", "BRL")).toEqual([]);
    expect(sortedClasses("USD", ["fiis", "reits"])[0]).toBe("reits");
  });
});

describe("boxTotals", () => {
  const priced = (ticker: string, extra: Partial<Position>) =>
    position(ticker, { unrealized_profit: "0.00", total_return: "0.00", ...extra });

  it("pondera pelo aplicado, e não pela média das porcentagens", () => {
    const totals = boxTotals(
      [
        priced("A", { total_cost: "900.00", unrealized_profit: "90.00", total_return: "180.00" }),
        priced("B", { total_cost: "100.00", unrealized_profit: "-50.00", total_return: "-50.00" }),
      ],
      [],
    );
    expect(totals.change).toBe("4.00");
    expect(totals.returned).toBe("13.00");
    expect(totals.left_out).toBe(0);
  });

  it("hoje compara com o valor de ontem", () => {
    const [up] = [priced("A", { market_value: "102.00", day_change: "2.00" })];
    expect(boxTotals([up], []).day).toBe("2.00");
    expect(boxTotals([priced("A", {})], []).day).toBeNull();
  });

  it("quem está sem cotação sai da conta e é contado; proventos somam todos", () => {
    const totals = boxTotals(
      [priced("A", { unrealized_profit: "10.00", total_return: "10.00" }), position("B")].map(
        (p) => ({ ...p, income_received: "5.00" }),
      ),
      [],
    );
    expect(totals).toMatchObject({ change: "10.00", left_out: 1, income: "10.00" });
  });

  it("renda fixa: rendimento sobre o aportado, sem variação; o desconhecido fica fora", () => {
    const totals = boxTotals([], [holding("CDB"), holding("Antigo", { incomplete: true })]);
    expect(totals).toMatchObject({ change: null, returned: "20.00", left_out: 1 });
  });
});

describe("brokersText", () => {
  it("junta os nomes e devolve null sem corretora", () => {
    expect(brokersText(position("A", { brokers: ["Inter", "XP"] }))).toBe("Inter, XP");
    expect(brokersText(position("A", { brokers: [] }))).toBeNull();
    expect(brokersText(position("A"))).toBeNull();
  });
});

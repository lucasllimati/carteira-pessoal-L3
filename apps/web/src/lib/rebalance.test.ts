import { describe, expect, it } from "vitest";

import type { Position, TickerTarget } from "./api";
import { formatHundredths, percentToHundredths } from "./classes";
import {
  autoDistribute,
  ceilingStatus,
  distributionNote,
  targetGap,
  tickerTargetRows,
  tickerTargetsSum,
} from "./rebalance";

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

describe("ceilingStatus", () => {
  it("diz quanto o preço está abaixo do teto", () => {
    expect(ceilingStatus("20.00")).toEqual({ kind: "below", pct: "20.00" });
  });

  it("diz quanto passou do teto, sem o sinal", () => {
    expect(ceilingStatus("-7.14")).toEqual({ kind: "above", pct: "7.14" });
  });

  it("no teto (ou sem cotação) não tem distância", () => {
    expect(ceilingStatus("0.00")).toEqual({ kind: "at", pct: "0.00" });
    expect(ceilingStatus(null)).toBeNull();
  });
});

describe("targetGap", () => {
  it("separa o que falta do que passou da meta", () => {
    expect(targetGap("120.00")).toEqual({ kind: "missing", amount: "120.00" });
    expect(targetGap("-120.00")).toEqual({ kind: "above", amount: "120.00" });
  });

  it("diferença de centavos conta como na meta", () => {
    expect(targetGap("0.00")).toEqual({ kind: "on_target", amount: "0.00" });
    expect(targetGap("-0.00")).toEqual({ kind: "on_target", amount: "0.00" });
    expect(targetGap(null)).toBeNull();
  });
});

describe("tickerTargetsSum", () => {
  const targets: TickerTarget[] = [
    { currency: "BRL", asset_class: "acoes", ticker: "ITSA4", target_pct: "60.00" },
    { currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "12.50" },
    { currency: "USD", asset_class: "acoes", ticker: "X", target_pct: "100.00" },
  ];

  it("soma em centésimos só as metas da classe e da moeda", () => {
    expect(tickerTargetsSum(targets, "BRL", "acoes")).toBe(7250);
  });

  it("sem metas na classe não há soma", () => {
    expect(tickerTargetsSum(targets, "BRL", "fiis")).toBeNull();
  });
});

describe("tickerTargetRows", () => {
  const targets: TickerTarget[] = [
    { currency: "BRL", asset_class: "acoes", ticker: "ITSA4", target_pct: "60.00" },
    { currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "40.00" },
    { currency: "BRL", asset_class: "fiis", ticker: "MXRF11", target_pct: "100.00" },
  ];

  it("junta os ativos da classe com os que só têm meta, com o valor no formato do campo", () => {
    const positions = [
      position("ITSA4"),
      position("BBAS3"),
      position("MXRF11", { asset_class: "fiis" }),
      position("VOO", { currency: "USD", asset_class: "etfs_exterior" }),
    ];

    const rows = tickerTargetRows(positions, targets, "BRL", "acoes");

    expect(rows).toEqual([
      { ticker: "BBAS3", value: "", held: true },
      { ticker: "ITSA4", value: "60", held: true },
      { ticker: "VALE3", value: "40", held: false },
    ]);
  });

  it("mantém as casas decimais da meta", () => {
    const rows = tickerTargetRows(
      [position("ITSA4")],
      [{ currency: "BRL", asset_class: "acoes", ticker: "ITSA4", target_pct: "33.50" }],
      "BRL",
      "acoes",
    );

    expect(rows[0]?.value).toBe("33,5");
  });
});

describe("autoDistribute", () => {
  const sum = (values: Record<string, string>) =>
    Object.values(values).reduce((total, text) => total + (percentToHundredths(text) ?? 0), 0);

  function rowsOf(positions: Position[], targets: TickerTarget[] = []) {
    return tickerTargetRows(positions, targets, "BRL", "acoes");
  }

  it("divide igualmente: 100% em 12 ativos dá 8,34% aos quatro primeiros e 8,33% aos demais", () => {
    const tickers =
      "ABCB4 BBAS3 BBSE3 CXSE3 EGIE3 ISAE4 ITSA4 KLBN4 SANB4 SAPR4 TAEE11 TAEE4".split(" ");
    const positions = tickers.map((ticker) => position(ticker));

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "equal");

    expect(result?.count).toBe(12);
    expect(sum(result?.values ?? {})).toBe(10000);
    expect(tickers.map((ticker) => result?.values[ticker])).toEqual([
      "8,34",
      "8,34",
      "8,34",
      "8,34",
      "8,33",
      "8,33",
      "8,33",
      "8,33",
      "8,33",
      "8,33",
      "8,33",
      "8,33",
    ]);
  });

  it("divide igualmente só entre os ativos que estão na carteira e limpa os sem posição", () => {
    const positions = [position("BBAS3"), position("ITSA4")];
    const targets: TickerTarget[] = [
      { currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "40.00" },
    ];

    const result = autoDistribute(rowsOf(positions, targets), positions, "BRL", "acoes", "equal");

    expect(result?.values).toEqual({ BBAS3: "50", ITSA4: "50", VALE3: "" });
    expect(result?.count).toBe(2);
  });

  it("sem nenhum ativo na carteira, divide entre os que têm meta", () => {
    const targets: TickerTarget[] = [
      { currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "70.00" },
      { currency: "BRL", asset_class: "acoes", ticker: "PETR4", target_pct: "30.00" },
    ];

    const result = autoDistribute(rowsOf([], targets), [], "BRL", "acoes", "equal");

    expect(result?.values).toEqual({ PETR4: "50", VALE3: "50" });
  });

  it("um único ativo fica com 100%", () => {
    const positions = [position("ITSA4")];

    expect(autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "equal")?.values).toEqual({
      ITSA4: "100",
    });
    expect(autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight")?.values).toEqual({
      ITSA4: "100",
    });
  });

  it("sem linhas não há o que distribuir", () => {
    expect(autoDistribute([], [], "BRL", "acoes", "equal")).toBeNull();
    expect(autoDistribute([], [], "BRL", "acoes", "weight")).toBeNull();
  });

  it("pelo valor atual: cada ativo recebe o peso que tem hoje na classe", () => {
    const positions = [
      position("BBAS3", { market_value: "300.00" }),
      position("ITSA4", { market_value: "100.00" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ BBAS3: "75", ITSA4: "25" });
  });

  it("pelo valor atual: soma 100% mesmo com divisão que não fecha", () => {
    const positions = [
      position("AAA3", { market_value: "100.00" }),
      position("BBB3", { market_value: "100.00" }),
      position("CCC3", { market_value: "100.00" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ AAA3: "33,34", BBB3: "33,33", CCC3: "33,33" });
    expect(sum(result?.values ?? {})).toBe(10000);
  });

  it("pelo valor atual: sem cotação usa o valor aplicado; sem posição fica sem meta", () => {
    const positions = [
      position("BBAS3", { market_value: null, total_cost: "50.00" }),
      position("ITSA4", { market_value: "150.00" }),
    ];
    const targets: TickerTarget[] = [
      { currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "10.00" },
    ];

    const result = autoDistribute(rowsOf(positions, targets), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ BBAS3: "25", ITSA4: "75", VALE3: "" });
    expect(result?.count).toBe(2);
  });

  it("pelo valor atual: ignora posições de outra classe e de outra moeda", () => {
    const positions = [
      position("BBAS3", { market_value: "100.00" }),
      position("MXRF11", { asset_class: "fiis", market_value: "900.00" }),
      position("VOO", { currency: "USD", asset_class: "etfs_exterior", market_value: "900.00" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ BBAS3: "100" });
  });

  it("pelo valor atual: sem valor em nenhuma posição não há o que proporcionar", () => {
    const positions = [
      position("BBAS3", { market_value: null, total_cost: "0.00" }),
      position("ITSA4", { market_value: "0.00", total_cost: "0.00" }),
    ];

    expect(autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight")).toBeNull();
  });

  it("pelo valor atual: valor ilegível conta como zero em vez de quebrar", () => {
    const positions = [
      position("BBAS3", { market_value: "abc", total_cost: "xyz" }),
      position("ITSA4", { market_value: "10.00" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ BBAS3: "", ITSA4: "100" });
  });

  it("pelo valor atual: ativo pequeno demais para chegar a 0,01% fica sem meta", () => {
    const positions = [
      position("BIG3", { market_value: "1000000.00" }),
      position("TINY3", { market_value: "0.01" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ BIG3: "100", TINY3: "" });
    expect(result?.count).toBe(1);
  });
});

describe("distributionNote", () => {
  const ok = "Confira e clique em “Salvar metas”.";

  it("diz entre quantos ativos dividiu e pede para conferir antes de salvar", () => {
    expect(distributionNote("equal", { values: { A: "50", B: "50" }, count: 2 })).toBe(
      `Dividido por igual entre 2 ativos. ${ok}`,
    );
    expect(distributionNote("equal", { values: { A: "100" }, count: 1 })).toBe(
      `Dividido por igual entre 1 ativo. ${ok}`,
    );
  });

  it("explica o critério do valor atual, inclusive o que vale sem cotação", () => {
    expect(distributionNote("weight", { values: { A: "100" }, count: 1 })).toBe(
      `Metas pelo valor atual de cada ativo (sem cotação, o valor aplicado). ${ok}`,
    );
  });

  it("cita quem ficou sem meta e por quê, no singular", () => {
    expect(distributionNote("equal", { values: { A: "100", VALE3: "" }, count: 1 })).toBe(
      `Dividido por igual entre 1 ativo. Ficou sem meta: VALE3 (sem posição). ${ok}`,
    );
    expect(distributionNote("weight", { values: { A: "100", TINY3: "" }, count: 1 })).toBe(
      `Metas pelo valor atual de cada ativo (sem cotação, o valor aplicado). ` +
        `Ficou sem meta: TINY3 (sem posição ou valor muito pequeno). ${ok}`,
    );
  });

  it("no plural lista até três e conta o resto", () => {
    const values = { A: "100", B: "", C: "", D: "", E: "", F: "" };
    expect(distributionNote("equal", { values, count: 1 })).toBe(
      `Dividido por igual entre 1 ativo. Ficaram sem meta: B, C, D e mais 2 (sem posição). ${ok}`,
    );
    expect(distributionNote("equal", { values: { A: "100", B: "", C: "" }, count: 1 })).toContain(
      "Ficaram sem meta: B e C (sem posição).",
    );
  });
});

describe("autoDistribute: casos de borda", () => {
  const rowsOf = (positions: Position[]) => tickerTargetRows(positions, [], "BRL", "acoes");

  it("pelo valor atual: restos desiguais dão o centésimo ao maior resto, depois à ordem", () => {
    // 3:3:1 sobre 7 = 42,857..%, 42,857..% e 14,285..%: sobram 2 centésimos, para os restos maiores
    const positions = [
      position("AAA3", { market_value: "300.00" }),
      position("BBB3", { market_value: "300.00" }),
      position("CCC3", { market_value: "100.00" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ AAA3: "42,86", BBB3: "42,86", CCC3: "14,28" });
  });

  it("pelo valor atual: valor acima do inteiro seguro continua somando 100%", () => {
    const positions = [
      position("AAA3", { market_value: "90071992547409930.00" }),
      position("BBB3", { market_value: "90071992547409930.00" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ AAA3: "50", BBB3: "50" });
  });

  it("pelo valor atual: posição sem valor nenhum (custo zero e sem cotação) fica sem meta", () => {
    const positions = [
      position("AAA3", { market_value: null, total_cost: "0.00" }),
      position("BBB3", { market_value: "10.00" }),
    ];

    const result = autoDistribute(rowsOf(positions), positions, "BRL", "acoes", "weight");

    expect(result?.values).toEqual({ AAA3: "", BBB3: "100" });
  });

  it("os valores escritos voltam a ser lidos como meta (ida e volta de 0 a 100%)", () => {
    for (let hundredths = 0; hundredths <= 10000; hundredths++) {
      expect(percentToHundredths(formatHundredths(hundredths))).toBe(hundredths);
    }
  });
});

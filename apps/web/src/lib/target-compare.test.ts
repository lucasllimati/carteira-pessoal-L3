import { describe, expect, it } from "vitest";

import type { ClassSlice, Holding, Position, TickerTarget } from "./api";
import {
  classTargets,
  compareSlices,
  compareWithTargets,
  formatTarget,
  gapWords,
  targetSumNote,
  targetView,
  tickerItems,
  tickerTargetsOf,
  type CompareItem,
  unsetNote,
} from "./target-compare";

const item = (key: string, amount: string, label = key): CompareItem => ({ key, label, amount });

describe("compareWithTargets", () => {
  it("compara o atual com a meta de cada parte e diz quanto falta ou sobra", () => {
    const result = compareWithTargets(
      [item("A", "6000.00"), item("B", "4000.00")],
      [
        { key: "A", label: "A", hundredths: 5000 },
        { key: "B", label: "B", hundredths: 5000 },
      ],
    );
    expect(result.total).toBe("10000.00");
    expect(result.rows.map((row) => [row.key, row.percent, row.target, row.targetAmount])).toEqual([
      ["A", 60, 5000, "5000.00"],
      ["B", 40, 5000, "5000.00"],
    ]);
    expect(result.rows.map((row) => row.gap)).toEqual(["-1000.00", "1000.00"]);
    expect(result.targetSum).toBe(10000);
    expect(result.unset).toEqual([]);
  });

  it("parte sem meta fica sem meta e sem diferença, e entra em `unset`", () => {
    const result = compareWithTargets(
      [item("A", "7000.00"), item("B", "3000.00")],
      [{ key: "A", label: "A", hundredths: 6000 }],
    );
    const [a, b] = result.rows;
    expect(a.gap).toBe("-1000.00");
    expect(b).toMatchObject({ target: null, targetAmount: null, gap: null });
    expect(result.unset).toEqual(["B"]);
    expect(result.targetSum).toBe(6000);
  });

  it("meta de quem não tem posição vira linha vazia, no fim, com tudo por comprar", () => {
    const result = compareWithTargets(
      [item("A", "8000.00")],
      [
        { key: "A", label: "A", hundredths: 8000 },
        { key: "Z", label: "Z", hundredths: 500 },
        { key: "Y", label: "Y", hundredths: 1500 },
      ],
    );
    expect(result.rows.map((row) => row.key)).toEqual(["A", "Y", "Z"]);
    const y = result.rows[1];
    expect(y).toMatchObject({ amount: "0.00", percent: 0, empty: true, targetAmount: "1200.00" });
    expect(y.gap).toBe("1200.00");
    expect(result.rows[0].empty).toBe(false);
  });

  it("arredonda o valor da meta em centavos, meio para cima, sem float", () => {
    // 0,01% de R$ 100,05 = R$ 0,010005 -> R$ 0,01; 33,33% de R$ 100,05 = R$ 33,35 (33,3466...).
    const result = compareWithTargets(
      [item("A", "100.05")],
      [{ key: "A", label: "A", hundredths: 3333 }],
    );
    expect(result.rows[0].targetAmount).toBe("33.35");
    expect(result.rows[0].gap).toBe("-66.70");
    const tiny = compareWithTargets(
      [item("A", "100.05")],
      [{ key: "A", label: "A", hundredths: 1 }],
    );
    expect(tiny.rows[0].targetAmount).toBe("0.01");
  });

  it("empate exato vai para o par, como a API (5% de R$ 10,50 = R$ 0,52)", () => {
    const result = compareWithTargets(
      [item("A", "10.50")],
      [{ key: "A", label: "A", hundredths: 500 }],
    );
    expect(result.rows[0].targetAmount).toBe("0.52");
    expect(result.rows[0].gap).toBe("-9.98");
  });

  it("valores grandes ficam exatos (acima de 2^53 centavos)", () => {
    const result = compareWithTargets(
      [item("A", "90071992547409.93")],
      [{ key: "A", label: "A", hundredths: 10000 }],
    );
    expect(result.rows[0].targetAmount).toBe("90071992547409.93");
    expect(result.rows[0].gap).toBe("0.00");
  });

  it("sem nada investido, só as metas aparecem e ninguém divide por zero", () => {
    const result = compareWithTargets([], [{ key: "A", label: "A", hundredths: 10000 }]);
    expect(result.total).toBe("0.00");
    expect(result.rows).toHaveLength(1);
    expect(result.rows[0]).toMatchObject({
      percent: 0,
      targetAmount: "0.00",
      gap: "0.00",
      empty: true,
    });
  });

  it("meta zero é o mesmo que sem meta", () => {
    const result = compareWithTargets(
      [item("A", "100.00")],
      [{ key: "A", label: "A", hundredths: 0 }],
    );
    expect(result.rows[0].target).toBeNull();
    expect(result.targetSum).toBe(0);
  });

  it("a fatia 'Sem meta' da rosca da meta completa o que falta para 100%", () => {
    const result = compareWithTargets(
      [item("A", "100.00"), item("B", "100.00")],
      [{ key: "A", label: "A", hundredths: 6000 }],
    );
    expect(
      compareSlices(result).target.map((slice) => [slice.key, slice.percent, slice.amount]),
    ).toEqual([
      ["A", 60, "120.00"],
      ["__sem_meta__", 40, "80.00"],
    ]);
  });

  it("com as metas em 100% não há fatia 'Sem meta'", () => {
    const result = compareWithTargets(
      [item("A", "100.00")],
      [{ key: "A", label: "A", hundredths: 10000 }],
    );
    expect(compareSlices(result).target.map((slice) => slice.key)).toEqual(["A"]);
  });
});

describe("compareSlices", () => {
  const eight = Array.from({ length: 8 }, (_, i) => item(`T${i + 1}`, `${(8 - i) * 100}.00`));

  it("passando de 6 partes, o resto vira Outros nas duas roscas, com as mesmas cores", () => {
    const targets = eight.map((entry) => ({
      key: entry.key,
      label: entry.label,
      hundredths: 1250,
    }));
    const comparison = compareWithTargets(eight, targets);
    const { current, target } = compareSlices(comparison);
    expect(current.map((slice) => slice.key)).toEqual([
      "T1",
      "T2",
      "T3",
      "T4",
      "T5",
      "T6",
      "__outros__",
    ]);
    expect(target.map((slice) => slice.key)).toEqual(current.map((slice) => slice.key));
    expect(current.map((slice) => slice.colorIndex)).toEqual([0, 1, 2, 3, 4, 5, 6]);
    expect(target.map((slice) => slice.colorIndex)).toEqual(
      current.map((slice) => slice.colorIndex),
    );
    const others = current[6];
    expect(others).toMatchObject({ other: true, label: "Outros", amount: "300.00" });
    expect(target[6]).toMatchObject({ other: true, percent: 25, amount: "900.00" });
  });

  it("com Outros e Sem meta juntos, os valores da rosca da meta fecham o total", () => {
    const rows = Array.from({ length: 9 }, (_, i) => item(`T${i + 1}`, "100.00"));
    // Metas de 5% em todos (soma 45%): 6 mostrados, Outros = 3 x 5%, Sem meta = 55%.
    const targets = rows.map((entry) => ({ key: entry.key, label: entry.label, hundredths: 500 }));
    const { target } = compareSlices(compareWithTargets(rows, targets));
    const sum = target.reduce((total, slice) => total + Number(slice.amount), 0);
    const last = target[target.length - 1];

    expect(target.map((slice) => slice.key).slice(-2)).toEqual(["__outros__", "__sem_meta__"]);
    expect(last).toMatchObject({ unset: true, percent: 55, amount: "495.00" });
    expect(sum).toBeCloseTo(900, 5);
  });

  it("7 partes cabem sem Outros (uma parte sozinha não vira Outros)", () => {
    const seven = eight.slice(0, 7);
    const { current } = compareSlices(compareWithTargets(seven, []));
    expect(current).toHaveLength(7);
    expect(current.some((slice) => slice.other)).toBe(false);
  });

  it("quem só tem meta aparece na rosca da meta e não na de hoje", () => {
    const comparison = compareWithTargets(
      [item("A", "100.00")],
      [
        { key: "A", label: "A", hundredths: 7000 },
        { key: "Z", label: "Z", hundredths: 3000 },
      ],
    );
    const { current, target } = compareSlices(comparison);
    expect(current.map((slice) => slice.key)).toEqual(["A"]);
    expect(target.map((slice) => slice.key)).toEqual(["A", "Z"]);
  });

  it("sem nenhuma meta, a rosca da meta fica vazia (sem 'Sem meta' de 100%)", () => {
    const { target } = compareSlices(compareWithTargets([item("A", "100.00")], []));
    expect(target).toEqual([]);
  });
});

describe("gapWords", () => {
  it("falta, sobra ou na meta; nunca só pela cor", () => {
    expect(gapWords("1000.00")).toEqual({ kind: "falta", amount: "1000.00" });
    expect(gapWords("-250.50")).toEqual({ kind: "sobra", amount: "250.50" });
    expect(gapWords("0.00")).toEqual({ kind: "na-meta", amount: "0.00" });
    expect(gapWords(null)).toBeNull();
  });
});

const slice = (asset_class: ClassSlice["asset_class"], target: string | null): ClassSlice => ({
  currency: "BRL",
  asset_class,
  current_value: "0.00",
  total_cost: "0.00",
  weight_pct: "0.00",
  target_pct: target,
  positions: 1,
  target_gap: null,
});

describe("classTargets", () => {
  it("usa as metas da moeda escolhida, pelo nome da classe", () => {
    const usd = { ...slice("stocks", "100.00"), currency: "USD" as const };
    const targets = classTargets([slice("acoes", "60.00"), slice("fiis", "40.00"), usd], "BRL");
    expect(targets).toEqual([
      { key: "Ações", label: "Ações", hundredths: 6000 },
      { key: "FIIs", label: "FIIs", hundredths: 4000 },
    ]);
  });

  it("ignora classe sem meta", () => {
    expect(classTargets([slice("acoes", null), slice("fiis", "10.00")], "BRL")).toEqual([
      { key: "FIIs", label: "FIIs", hundredths: 1000 },
    ]);
  });
});

function position(ticker: string, over: Partial<Position> = {}): Position {
  return {
    ticker,
    name: null,
    quantity: "10",
    average_cost: "10",
    total_cost: "100.00",
    currency: "BRL",
    market_price: null,
    market_value: null,
    unrealized_profit: null,
    unrealized_pct: null,
    day_change_pct: null,
    price_vs_average_pct: null,
    quote_as_of: null,
    weight_pct: "0.00",
    asset_class: "fiis",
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
    class_weight_pct: "0.00",
    target_pct: null,
    target_gap: null,
    ...over,
  } as Position;
}

const target = (ticker: string, pct: string, over: Partial<TickerTarget> = {}): TickerTarget => ({
  currency: "BRL",
  asset_class: "fiis",
  ticker,
  target_pct: pct,
  ...over,
});

describe("tickerItems", () => {
  it("só os ativos da classe e da moeda, pelo valor de mercado (ou o custo sem cotação)", () => {
    const items = tickerItems(
      [
        position("AAA11", { market_value: "250.00" }),
        position("BBB11"),
        position("CCC3", { asset_class: "acoes" }),
        position("DDD11", { currency: "USD", market_value: "999.00" }),
      ],
      "BRL",
      "fiis",
    );
    expect(items).toEqual([
      { key: "AAA11", label: "AAA11", amount: "250.00" },
      { key: "BBB11", label: "BBB11", amount: "100.00" },
    ]);
  });

  it("ativo zerado não entra", () => {
    expect(
      tickerItems([position("AAA11", { market_value: "0.00", total_cost: "0.00" })], "BRL", "fiis"),
    ).toEqual([]);
  });
});

describe("tickerTargetsOf", () => {
  it("só as metas da classe e da moeda", () => {
    const targets = tickerTargetsOf(
      [
        target("AAA11", "60.00"),
        target("BBB11", "40.00"),
        target("CCC3", "100.00", { asset_class: "acoes" }),
        target("DDD11", "100.00", { currency: "USD" }),
      ],
      "BRL",
      "fiis",
    );
    expect(targets.map((entry) => [entry.key, entry.hundredths])).toEqual([
      ["AAA11", 6000],
      ["BBB11", 4000],
    ]);
  });
});

describe("unsetNote", () => {
  it("lista quem ficou sem meta, até três nomes e o resto em número", () => {
    expect(unsetNote([])).toBeNull();
    expect(unsetNote(["A"])).toBe("Sem meta definida: A.");
    expect(unsetNote(["A", "B"])).toBe("Sem meta definida: A e B.");
    expect(unsetNote(["A", "B", "C"])).toBe("Sem meta definida: A, B e C.");
    expect(unsetNote(["A", "B", "C", "D", "E"])).toBe("Sem meta definida: A, B, C e mais 2.");
  });
});

describe("formatTarget", () => {
  it("meta em centésimos de %, com vírgula e sem zeros à toa", () => {
    expect(formatTarget(2500)).toBe("25%");
    expect(formatTarget(1250)).toBe("12,5%");
    expect(formatTarget(1005)).toBe("10,05%");
    expect(formatTarget(1)).toBe("0,01%");
  });
});

describe("targetSumNote", () => {
  it("só avisa quando as metas não fecham 100%", () => {
    expect(targetSumNote(10000)).toBeNull();
    expect(targetSumNote(0)).toBeNull();
    expect(targetSumNote(9000)).toBe("As metas somam 90%: faltam 10% para 100%.");
    expect(targetSumNote(10500)).toBe("As metas somam 105%: passam 5% de 100%.");
  });
});

function heldPosition(
  ticker: string,
  asset_class: Position["asset_class"],
  value: string,
  over: Partial<Position> = {},
): Position {
  return position(ticker, { asset_class, market_value: value, ...over });
}

describe("targetView", () => {
  const base = {
    chosenClass: null,
    classes: ["fiis", "acoes"] as Position["asset_class"][],
    currency: "BRL" as const,
    positions: [heldPosition("AAA11", "fiis", "300.00"), heldPosition("BBB3", "acoes", "100.00")],
    holdings: [] as Holding[],
    classSlices: [slice("fiis", "60.00"), slice("acoes", "40.00")],
    tickerTargets: [target("AAA11", "100.00")],
    parts: [item("FIIs", "300.00"), item("Ações", "100.00")],
  };

  it("tipo com metas das classes: pronto, comparando as partes", () => {
    const view = targetView({ ...base, dimension: "classe" });
    expect(view.ready).toBe(true);
    if (view.ready) expect(view.comparison.rows.map((row) => row.key)).toEqual(["FIIs", "Ações"]);
  });

  it("tipo sem metas: diz onde definir; com uma classe só e sem metas, nada", () => {
    expect(targetView({ ...base, dimension: "classe", classSlices: [] })).toEqual({
      ready: false,
      hint: "Defina as metas em Posições, na aba Balanceamento, para comparar.",
    });
    expect(
      targetView({ ...base, dimension: "classe", classSlices: [], classes: ["fiis"] }),
    ).toEqual({
      ready: false,
      hint: null,
    });
  });

  it("tipo com uma classe só, mas metas em duas: mostra a que falta comprar", () => {
    const view = targetView({
      ...base,
      dimension: "classe",
      classes: ["acoes"],
      parts: [item("Ações", "100.00")],
    });
    expect(view.ready).toBe(true);
    if (view.ready)
      expect(view.comparison.rows.some((row) => row.empty && row.key === "FIIs")).toBe(true);
  });

  it("tipo com uma classe escolhida: não há o que comparar", () => {
    expect(targetView({ ...base, dimension: "classe", chosenClass: "fiis" })).toEqual({
      ready: false,
      hint: null,
    });
  });

  it("ativo sem classe escolhida pede a classe; com uma classe só, usa ela", () => {
    expect(targetView({ ...base, dimension: "ativo" })).toEqual({
      ready: false,
      hint: "Escolha uma classe para comparar os ativos com as metas deles.",
    });
    const sole = targetView({ ...base, dimension: "ativo", classes: ["fiis"] });
    expect(sole.ready).toBe(true);
  });

  it("ativo da classe: usa as metas dos ativos; sem elas, diz onde definir", () => {
    const view = targetView({ ...base, dimension: "ativo", chosenClass: "fiis" });
    expect(view.ready).toBe(true);
    expect(targetView({ ...base, dimension: "ativo", chosenClass: "acoes" })).toMatchObject({
      ready: false,
      hint: "Defina as metas em Posições, na aba Balanceamento, para comparar.",
    });
  });

  it("ativo: investimento por valor da classe vira aviso; classe só com eles, nada a comparar", () => {
    const holding = {
      currency: "BRL",
      asset_class: "fiis",
      is_emergency_reserve: false,
      closed: false,
    } as Holding;
    const noted = targetView({
      ...base,
      dimension: "ativo",
      chosenClass: "fiis",
      holdings: [holding],
    });
    expect(noted.ready && noted.notes).toEqual([
      "Investimentos por valor desta classe ficam de fora da comparação.",
    ]);
    const only = targetView({
      ...base,
      dimension: "ativo",
      chosenClass: "fiis",
      positions: [],
      holdings: [holding],
    });
    expect(only).toEqual({ ready: false, hint: null });
  });

  it("outras dimensões não têm meta", () => {
    expect(targetView({ ...base, dimension: "setor" })).toEqual({ ready: false, hint: null });
  });

  it("só olha a moeda escolhida", () => {
    const usd = targetView({ ...base, dimension: "classe", currency: "USD" });
    expect(usd).toMatchObject({ ready: false });
  });
});

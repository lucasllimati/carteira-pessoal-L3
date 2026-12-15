import { describe, expect, it } from "vitest";

import {
  classShares,
  consolidate,
  financeCategories,
  positionRows,
  receivedMonths,
  shareCurrencies,
} from "./family";

const position = (
  ticker: string,
  currency: "BRL" | "USD",
  total_cost: string,
  market_value: string | null,
) => ({ ticker, currency, total_cost, market_value });

describe("positionRows", () => {
  it("usa o valor de mercado quando há, senão o custo, e ordena do maior para o menor", () => {
    const rows = positionRows(
      [
        position("AAAA3", "BRL", "100.00", null),
        position("BBBB3", "BRL", "50.00", "500.00"),
        position("VOO", "USD", "900.00", null),
      ],
      "BRL",
    );

    expect(rows.map((r) => [r.ticker, r.value, r.quoted])).toEqual([
      ["BBBB3", "500.00", true],
      ["AAAA3", "100.00", false],
    ]);
  });
});

describe("shareCurrencies", () => {
  it("junta as moedas das posições, dos investimentos por valor e dos proventos", () => {
    const found = shareCurrencies({
      positions: [{ currency: "USD" }],
      holdings: [{ currency: "BRL" }],
      income: [{ currency: "BRL" }],
    });

    expect(found).toEqual(["BRL", "USD"]);
  });

  it("sem nada, não há moeda", () => {
    expect(shareCurrencies({ positions: [], holdings: [], income: [] })).toEqual([]);
  });
});

describe("receivedMonths", () => {
  it("pega os últimos 12 meses até o atual, da moeda pedida", () => {
    const months = Array.from({ length: 14 }, (_, i) => ({
      month: `${i < 12 ? 2025 : 2026}-${String((i % 12) + 1).padStart(2, "0")}`,
      currency: "BRL" as const,
      amount: "1.00",
    }));

    const result = receivedMonths(months, "BRL", "2026-01");

    expect(result).toHaveLength(12);
    expect(result[0].month).toBe("2025-02");
    expect(result.at(-1)?.month).toBe("2026-01");
  });
});

describe("classShares", () => {
  it("soma o valor por classe e diz a fatia de cada uma, da maior à menor", () => {
    const rows = [
      { asset_class: "fiis", value: "100.00" },
      { asset_class: "acoes", value: "250.00" },
      { asset_class: "fiis", value: "50.00" },
    ];

    expect(classShares(rows)).toEqual([
      { assetClass: "acoes", value: "250.00", share: "62.5" },
      { assetClass: "fiis", value: "150.00", share: "37.5" },
    ]);
  });

  it("sem valor, não há fatia", () => {
    expect(classShares([])).toEqual([]);
  });
});

describe("consolidate", () => {
  const people = [
    {
      classes: [
        { currency: "BRL" as const, asset_class: "acoes", current_value: "100.00" },
        { currency: "USD" as const, asset_class: "stocks", current_value: "10.00" },
      ],
    },
    { classes: [{ currency: "BRL" as const, asset_class: "acoes", current_value: "250.00" }] },
  ];

  it("converte o dólar pela PTAX e soma por pessoa e por classe", () => {
    const result = consolidate(people, "5.5");

    expect(result.total).toBe("405.00");
    expect(result.people.map((p) => p.value)).toEqual(["155.00", "250.00"]);
    expect(result.classes.map((c) => [c.assetClass, c.value])).toEqual([
      ["acoes", "350.00"],
      ["stocks", "55.00"],
    ]);
    expect(result.dollarsLeftOut).toBe("0.00");
  });

  it("sem PTAX deixa o dólar fora e diz quanto ficou de fora", () => {
    const result = consolidate(people, null);

    expect(result.total).toBe("350.00");
    expect(result.dollarsLeftOut).toBe("10.00");
    expect(result.classes.map((c) => c.assetClass)).toEqual(["acoes"]);
  });

  it("sem nada soma zero", () => {
    const result = consolidate([{ classes: [] }], null);

    expect(result.total).toBe("0.00");
    expect(result.people).toEqual([{ value: "0.00", share: "0.0" }]);
  });
});

describe("financeCategories", () => {
  const row = (name: string | null, total: string, kind: "expense" | "income" = "expense") => ({
    name,
    kind,
    currency: "BRL" as const,
    total,
  });

  it("ordena pela maior, dá nome ao que não tem categoria e mede a barra pela maior", () => {
    const rows = financeCategories(
      [row(null, "30.00"), row("Saúde", "120.00"), row("Salário", "500.00", "income")],
      "expense",
      "BRL",
    );
    expect(rows.map((r) => [r.label, r.width])).toEqual([
      ["Saúde", 100],
      ["Sem categoria", 25],
    ]);
  });

  it("não quebra com estorno maior que o gasto nem sem nada no mês", () => {
    expect(financeCategories([row("Pets", "-5.00")], "expense", "BRL")[0].width).toBe(0);
    expect(financeCategories([], "expense", "BRL")).toEqual([]);
  });
});

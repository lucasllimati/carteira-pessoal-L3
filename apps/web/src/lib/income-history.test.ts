import { describe, expect, it } from "vitest";

import {
  type HistoryFilters,
  type HistoryPayment,
  incomeEvolution,
  incomeHistory,
  lastPayments,
  projectedIncome,
} from "./income-history";
import { NO_PICKS } from "./income-picks";
import { outlookAsset, outlookMonth } from "./income-projection-fixture";

const pay = (
  day: string,
  ticker: string,
  amount: string,
  over: Partial<HistoryPayment> = {},
): HistoryPayment => ({ day, ticker, amount, kind: "dividendo", classKey: "acoes", ...over });
const FII = { kind: "rendimento", classKey: "fiis" } as const;
const PAYMENTS = [
  pay("2025-11-10", "ITSA4", "60.00"),
  pay("2025-12-10", "HGLG11", "40.00", FII),
  pay("2026-01-10", "HGLG11", "50.00", FII),
  pay("2026-03-10", "ITSA4", "20.00"), // o mês em curso não entra na média
  pay("2026-04-10", "ITSA4", "30.00"), // a receber
];
const OUTLOOK = [
  // Abril já tem os 30,00 lançados: só os 10,00 a mais são projeção.
  outlookMonth(
    "2026-04",
    outlookAsset({ recorded: "30.00", expected: "40.00", low: "35.00", eventual: "7.00" }),
  ),
  outlookMonth("2026-05", outlookAsset({ ticker: "HGLG11", expected: "45.00", low: "25.00" })),
];
const classOf = (ticker: string) => (ticker === "HGLG11" ? "fiis" : "acoes");
const projected = (mode: "normal" | "low" = "normal") =>
  projectedIncome(OUTLOOK, mode, (ticker) => ticker, classOf);
const ALL: HistoryFilters = {
  scope: "all",
  by: "year",
  year: "2026",
  picks: NO_PICKS,
};
const table = (over: Partial<HistoryFilters> = {}) =>
  incomeHistory(PAYMENTS, projected(), { ...ALL, ...over }, "2026-03-15");
const brief = (rows: { key: string; total: string; average: string | null }[]) =>
  rows.map((r) => [r.key, r.total, r.average]);

describe("incomeHistory", () => {
  it("por ano, soma o recebido e o previsto e divide a média só pelos meses fechados", () => {
    const found = table();
    // 2026: 50 + 20 + 30 a receber + 10 e 45 projetados; média de janeiro e fevereiro.
    expect(brief(found.rows)).toEqual([
      ["2026", "155.00", "25.00"],
      ["2025", "100.00", "50.00"],
    ]);
    expect(found.rows[0].forecast).toBe("85.00");
    expect(found.rows[0].cells[4]).toMatchObject({ amount: "45.00", expected: "45.00" });
    expect(brief([found.footer])).toEqual([["total", "255.00", "37.50"]]);
  });

  it("separa o que caiu do que está previsto", () => {
    expect(table({ scope: "received" }).footer.total).toBe("170.00");
    const forecast = table({ scope: "forecast" });
    expect(brief(forecast.rows)).toEqual([["2026", "85.00", null]]);
    expect(forecast.stats).toBeNull();
  });

  it("por ativo, mostra um ano só ou um ano por coluna", () => {
    const year = table({ by: "ticker", scope: "received" });
    expect(year.rows.map((r) => [r.key, r.total, r.share])).toEqual([
      ["HGLG11", "50.00", "71.4"],
      ["ITSA4", "20.00", "28.6"],
    ]);
    const every = table({ by: "ticker", scope: "received", year: "all" });
    expect(every.columns).toEqual(["2025", "2026"]);
    expect(brief(every.rows)[0]).toEqual(["HGLG11", "90.00", "22.50"]);
  });

  it("filtra por classe e ativo com a projeção; por tipo, sem ela", () => {
    expect(table({ picks: { ...NO_PICKS, classes: ["fiis"] } }).footer.total).toBe("135.00");
    expect(table({ picks: { ...NO_PICKS, tickers: ["ITSA4"] } }).footer.total).toBe("120.00");
    expect(table({ picks: { ...NO_PICKS, kinds: ["dividendo"] } }).footer.total).toBe("110.00");
    expect(table({ by: "class" }).rows.map((r) => r.key)).toEqual(["fiis", "acoes"]);
    const may = table({ by: "ticker" }).rows.find((r) => r.key === "HGLG11")!.cells[4];
    expect(may).toMatchObject({ amount: "45.00", projections: [{ ticker: "HGLG11" }] });
  });

  it("a pessimista troca só o que é projeção, e o eventual fica fora da soma", () => {
    const low = incomeHistory(PAYMENTS, projected("low"), ALL, "2026-03-15");
    expect(low.rows[0]).toMatchObject({ total: "130.00", forecast: "60.00" });
    expect(low.rows[0].cells[3]).toMatchObject({ amount: "35.00", eventual: "7.00" });
  });

  it("destaca o melhor mês e conta os meses sem provento", () => {
    expect(table().stats).toMatchObject({
      best: { month: "2025-11", amount: "60.00" },
      strongest: null,
      closedMonths: 4,
      withoutIncome: 1,
    });
  });

  it("sem nenhum provento, fica vazia", () => {
    const none = incomeHistory([], [], ALL, "2026-03-15");
    expect(none.rows).toEqual([]);
    expect(none.stats).toBeNull();
  });
});

describe("incomeEvolution", () => {
  it("compara cada mês com o anterior e com o mesmo mês do ano passado", () => {
    const paid = [
      pay("2024-02-10", "ITSA4", "10.00"),
      pay("2025-02-10", "ITSA4", "40.00"),
      pay("2026-01-10", "ITSA4", "80.00"),
      pay("2026-02-10", "ITSA4", "60.00"),
      pay("2026-03-02", "ITSA4", "5.00"),
      pay("2026-03-30", "ITSA4", "500.00"), // ainda não caiu
    ];
    const found = incomeEvolution(paid, "2026-03-15");
    expect(found.latest).toMatchObject({
      month: "2026-02",
      amount: "60.00",
      yearBefore: "40.00",
      fromPrevious: "-25.00",
      fromYearBefore: "50.00",
    });
    // O mês em curso aparece, mas sem variação: ainda pode receber.
    expect(found.months.at(-1)).toMatchObject({ amount: "5.00", open: true, fromPrevious: null });
    // Março de 2025 a fevereiro de 2026 contra os 12 antes: 140 contra 40.
    expect(found.twelve).toEqual({ now: "140.00", before: "40.00", change: "250.00" });
  });

  it("sem dois anos de história, não compara os 12 meses", () => {
    expect(incomeEvolution(PAYMENTS, "2026-03-15").twelve).toBeNull();
    expect(incomeEvolution([], "2026-03-15").latest).toBeNull();
  });
});

describe("lastPayments", () => {
  it("dá o último, a média, o menor e o maior dos últimos que caíram", () => {
    const found = lastPayments(PAYMENTS, 3, "2026-03-15");
    expect(found.all).toMatchObject({
      count: 3,
      last: { ticker: "ITSA4", amount: "20.00" },
      average: "36.67",
      min: { amount: "20.00" },
      max: { day: "2026-01-10", amount: "50.00" },
    });
    expect(found.tickers.map((t) => [t.ticker, t.count, t.average])).toEqual([
      ["ITSA4", 2, "40.00"],
      ["HGLG11", 2, "45.00"],
    ]);
  });

  it("junta dividendo e JCP do mesmo dia num pagamento só", () => {
    const paid = [
      pay("2026-03-01", "ITSA4", "1.00"),
      pay("2026-03-01", "ITSA4", "2.00", { kind: "jcp" }),
    ];
    expect(lastPayments(paid, 6, "2026-03-15").all).toMatchObject({ count: 1, average: "3.00" });
  });

  it("por cota, compara o ativo com ele mesmo e avisa o que ficou de fora", () => {
    const paid = [
      pay("2026-01-10", "HGLG11", "110.00", { perUnit: "1.1" }),
      pay("2026-02-10", "HGLG11", "240.00", { perUnit: "0.8" }),
      pay("2026-02-10", "ITSA4", "9.00", { perUnit: null }),
    ];
    const found = lastPayments(paid, 12, "2026-03-15", "unit");
    expect(found.unknown).toBe(1);
    expect(found.tickers).toHaveLength(1);
    expect(found.tickers[0]).toMatchObject({
      average: "0.95000000",
      min: { amount: "0.8", day: "2026-02-10" },
      max: { amount: "1.1" },
      lastVsAverage: "-15.79",
      paid: [{ day: "2026-01-10" }, { day: "2026-02-10" }],
    });
  });
});

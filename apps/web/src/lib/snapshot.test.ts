import { describe, expect, it } from "vitest";

import type { AssetClass } from "./api";
import { isPastDay, lastYearEnd, oneYearBefore, snapshotSummary } from "./snapshot";

const day = (quantity: string, value: string, at_cost = false) => ({ quantity, value, at_cost });
const asset = (
  ticker: string,
  asset_class: AssetClass,
  then: ReturnType<typeof day>,
  now: ReturnType<typeof day>,
) => ({ ticker, asset_class, then, now });

const NONE = day("0", "0.00");
const ASSETS = [
  asset("BBAS3", "acoes", NONE, day("20", "500.00", true)),
  asset("HGLG11", "fiis", day("10", "1600.00"), day("10", "1500.00")),
  asset("ITSA4", "acoes", day("100", "1100.00"), day("150", "2000.00")),
  asset("MXRF11", "fiis", day("100", "900.00"), NONE),
  asset("PETR4", "acoes", day("30", "400.00"), day("10", "1000.00")),
];
const tickers = (rows: { ticker: string }[]) => rows.map((r) => r.ticker);

describe("snapshotSummary", () => {
  it("soma as duas datas e conta os ativos de cada uma", () => {
    const summary = snapshotSummary(ASSETS, null);

    expect(summary.then).toEqual({ total: "4000.00", count: 4 });
    expect(summary.now).toEqual({ total: "5000.00", count: 4 });
    expect(summary.atCost).toBe(1);
  });

  it("mostra a parte de cada classe antes e agora, da maior de hoje para a menor", () => {
    expect(snapshotSummary(ASSETS, null).byClass).toEqual([
      {
        assetClass: "acoes",
        name: "Ações",
        then: "1500.00",
        now: "3500.00",
        thenShare: "37.50",
        nowShare: "70.00",
      },
      {
        assetClass: "fiis",
        name: "FIIs",
        then: "2500.00",
        now: "1500.00",
        thenShare: "62.50",
        nowShare: "30.00",
      },
    ]);
  });

  it("separa quem entrou, saiu, aumentou e diminuiu a quantidade", () => {
    const summary = snapshotSummary(ASSETS, null);

    expect(tickers(summary.entered)).toEqual(["BBAS3"]);
    expect(tickers(summary.left)).toEqual(["MXRF11"]);
    expect(tickers(summary.more)).toEqual(["ITSA4"]);
    expect(tickers(summary.less)).toEqual(["PETR4"]);
  });

  it("com valores ocultos, a ordem é a do nome e não a do tamanho", () => {
    const assets = [
      asset("AAAA11", "fiis", day("1", "1.00"), day("2", "9000.00")),
      asset("CCCC3", "acoes", NONE, day("1", "900.00")),
      asset("BBBB3", "acoes", NONE, day("1", "100.00")),
    ];

    const shown = snapshotSummary(assets, null);
    const hidden = snapshotSummary(assets, null, true);

    expect([shown.byClass[0]!.assetClass, tickers(shown.entered)]).toEqual([
      "fiis",
      ["CCCC3", "BBBB3"],
    ]);
    expect([hidden.byClass[0]!.assetClass, tickers(hidden.entered)]).toEqual([
      "acoes",
      ["BBBB3", "CCCC3"],
    ]);
  });

  it("com uma classe escolhida, só os ativos dela", () => {
    const summary = snapshotSummary(ASSETS, "fiis");

    expect(summary.then.total).toBe("2500.00");
    expect([summary.entered, summary.more].flat()).toEqual([]);
  });

  it("carteira vazia na data não tem parte em %", () => {
    expect(snapshotSummary([ASSETS[0]!], null).byClass[0]!.thenShare).toBeNull();
  });
});

describe("datas", () => {
  it("31/12 do ano passado e o mesmo dia do ano passado", () => {
    expect(lastYearEnd("2026-12-16")).toBe("2025-12-31");
    expect(oneYearBefore("2026-12-16")).toBe("2025-12-16");
    expect(oneYearBefore("2028-02-29")).toBe("2027-02-28");
  });

  it("só aceita data completa e anterior a hoje", () => {
    expect(
      ["", "0002-01-01", "2026-12-16", "2027-01-01"].some((d) => isPastDay(d, "2026-12-16")),
    ).toBe(false);
    expect(isPastDay("2024-06-28", "2026-12-16")).toBe(true);
  });
});

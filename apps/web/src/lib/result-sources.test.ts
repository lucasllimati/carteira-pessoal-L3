import { describe, expect, it } from "vitest";

import type { AssetClass } from "./api";
import { barWidth, contributionSummary, gainAbove } from "./result-sources";

const row = (ticker: string, asset_class: AssetClass, gain: string) => ({
  ticker,
  asset_class,
  start: "0.00",
  end: "0.00",
  money_in: "0.00",
  income: "0.00",
  gain,
});

const assets = [
  row("ITSA4", "acoes", "300.00"),
  row("PETR4", "acoes", "-120.50"),
  row("MXRF11", "fiis", "45.00"),
  row("HGLG11", "fiis", "-10.00"),
  row("IVVB11", "etfs", "0.00"),
];

describe("contributionSummary", () => {
  it("soma o resultado e agrupa por classe, do que mais ajudou ao que mais tirou", () => {
    const summary = contributionSummary(assets, null);

    expect(summary.total).toBe("214.50");
    expect(summary.byClass).toEqual([
      { assetClass: "acoes", name: "Ações", gain: "179.50" },
      { assetClass: "fiis", name: "FIIs", gain: "35.00" },
      { assetClass: "etfs", name: "ETFs", gain: "0.00" },
    ]);
  });

  it("com valores ocultos, as classes não ficam na ordem do ganho", () => {
    const rows = [row("MXRF11", "fiis", "900.00"), row("ITSA4", "acoes", "1.00")];

    expect(contributionSummary(rows, null).byClass[0].assetClass).toBe("fiis");
    expect(contributionSummary(rows, null, true).byClass[0].assetClass).toBe("acoes");
  });

  it("separa quem puxou para cima e para baixo, sem os zerados", () => {
    const summary = contributionSummary(assets, null, false, 1);

    expect(summary.up.map((r) => r.ticker)).toEqual(["ITSA4"]);
    expect(summary.down.map((r) => r.ticker)).toEqual(["PETR4"]);
    expect(summary.moreUp).toBe(1);
    expect(summary.moreDown).toBe(1);
  });

  it("com uma classe escolhida, só os ativos dela", () => {
    const summary = contributionSummary(assets, "fiis");

    expect(summary.total).toBe("35.00");
    expect(summary.up.map((r) => r.ticker)).toEqual(["MXRF11"]);
    expect(summary.down.map((r) => r.ticker)).toEqual(["HGLG11"]);
  });

  it("sem ativos, tudo zerado", () => {
    expect(contributionSummary([], null)).toEqual({
      total: "0.00",
      byClass: [],
      up: [],
      down: [],
      moreUp: 0,
      moreDown: 0,
    });
  });
});

describe("barWidth", () => {
  it("o maior em valor absoluto ocupa a barra toda", () => {
    const rows = [{ gain: "200.00" }, { gain: "-50.00" }];

    expect(barWidth("200.00", rows)).toBe(100);
    expect(barWidth("-50.00", rows)).toBe(25);
    expect(barWidth("0.00", [{ gain: "0.00" }])).toBe(0);
  });
});

describe("gainAbove", () => {
  it("soma o que passou do CDI e da inflação e avisa o que ficou de fora", () => {
    const above = (cdi: string | null, ipca: string | null, kind: AssetClass = "acoes") => ({
      ...row("X", kind, "1.00"),
      above_cdi: cdi,
      above_ipca: ipca,
    });
    const rows = [above("10.00", "20.00"), above("-4.00", "1.00", "fiis"), above(null, null)];

    expect(gainAbove(rows, null)).toEqual({ cdi: "6.00", ipca: "21.00", partial: true });
    expect(gainAbove(rows, "fiis")).toEqual({ cdi: "-4.00", ipca: "1.00", partial: false });
    expect(gainAbove(assets, null)).toBeNull();
  });
});

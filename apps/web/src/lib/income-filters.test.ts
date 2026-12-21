import { describe, expect, it } from "vitest";

import { analysisQuery, periodRange, toggle } from "./income-filters";

describe("periodRange", () => {
  const today = new Date(2026, 10, 23); // 23/11/2026

  it("12 meses termina no mês atual", () => {
    expect(periodRange("12m", today)).toEqual({ start: "2025-12", end: "2026-11" });
  });

  it("este ano e o ano passado", () => {
    expect(periodRange("year", today)).toEqual({ start: "2026-01", end: "2026-11" });
    expect(periodRange("last_year", today)).toEqual({ start: "2025-01", end: "2025-12" });
  });

  it("tudo começa no primeiro provento informado", () => {
    expect(periodRange("all", today, "2019-07-15")).toEqual({ start: "2019-07", end: "2026-11" });
    expect(periodRange("all", today, null)).toEqual({ start: "2025-12", end: "2026-11" });
  });
});

describe("analysisQuery", () => {
  it("repete a chave para cada valor e omite filtros vazios", () => {
    const query = analysisQuery({
      start: "2026-01",
      end: "2026-03",
      kinds: ["jcp", "dividendo"],
      classes: [],
      tickers: ["ITSA4"],
      sectors: [],
      codes: [],
      split: null,
    });

    expect(query).toBe("start=2026-01&end=2026-03&kind=dividendo&kind=jcp&ticker=ITSA4");
  });

  it("leva o setor (vazio = sem setor) e a divisão", () => {
    const query = analysisQuery({
      start: "2026-01",
      end: "2026-03",
      kinds: [],
      classes: [],
      tickers: [],
      sectors: ["Tijolo", ""],
      codes: [],
      split: "sector",
    });

    expect(query).toBe("start=2026-01&end=2026-03&sector=&sector=Tijolo&split=sector");
  });

  it("leva o código do recibo e a divisão por origem", () => {
    const query = analysisQuery({
      start: "2026-01",
      end: "2026-03",
      kinds: [],
      classes: [],
      tickers: ["KNRI11"],
      sectors: [],
      codes: ["KNRI13", "KNRI12"],
      split: "origin",
    });

    expect(query).toBe(
      "start=2026-01&end=2026-03&ticker=KNRI11&code=KNRI12&code=KNRI13&split=origin",
    );
  });
});

describe("toggle", () => {
  it("liga e desliga um valor sem repetir", () => {
    expect(toggle(["a"], "b")).toEqual(["a", "b"]);
    expect(toggle(["a", "b"], "a")).toEqual(["b"]);
  });
});

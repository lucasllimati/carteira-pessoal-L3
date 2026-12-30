import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "./api";
import type { CompanyReport, FundReport, SideAsset } from "./api";
import { factsOf, INDICATORS, loadFacts, peersOf, placesOf, usedIndicators } from "./indicators";

const side = (code: string, over: Partial<SideAsset> = {}): SideAsset => ({
  code,
  currency: "BRL",
  last_close: "10",
  last_date: "2026-12-29",
  paid_12m: "1",
  yield_pct: "10.00",
  values: ["100", "120", "90"],
  price_values: ["100", "115", "85"],
  total: "-10.00",
  price_total: "-15.00",
  volatility_pct: "22.00",
  ...over,
});
const COMPANY = { reference: "2026-09-30", book_value: "8", profit: "2" } as CompanyReport;
const FUND = {
  ticker: "ZZZZ11",
  reference: "2026-11-01",
  book_value: "12.5",
  vacancy: { reference: "2026-09-30", percent: "4.00", buildings: 1, doubtful: false },
} as FundReport;
const indicator = (key: string) => INDICATORS.find((i) => i.key === key)!;

describe("factsOf", () => {
  it("junta preço, balanço e maior queda", () => {
    const { values } = factsOf("ITSA4", side("ITSA4"), COMPANY, null);
    expect(values).toMatchObject({ total: -10, price: -15, yield: 10, earnings: 5, book: 1.25 });
    expect(values.drop).toBeCloseTo(-25);
    expect(values.vacancy).toBeNull();
  });
  it("FII usa o informe; vacância duvidosa fica de fora", () => {
    expect(factsOf("ZZZZ11", side("ZZZZ11"), null, FUND).values).toMatchObject({
      book: 0.8,
      vacancy: 4,
      earnings: null,
    });
    const doubtful = { ...FUND, vacancy: { ...FUND.vacancy!, doubtful: true } };
    expect(factsOf("ZZZZ11", side("ZZZZ11"), null, doubtful).values.vacancy).toBeNull();
  });
  it("sem resposta do Yahoo, nada é inventado", () => {
    const empty = side("NADA3", {
      last_close: null,
      yield_pct: null,
      total: null,
      price_total: null,
      volatility_pct: null,
      values: [],
    });
    const facts = factsOf("NADA3", empty, COMPANY, null);
    expect(facts.side).toBeNull();
    expect([facts.values.total, facts.values.earnings, facts.values.drop]).toEqual([
      null,
      null,
      null,
    ]);
  });
});

describe("placesOf", () => {
  const facts = [
    factsOf("A", side("A", { total: "5.00", volatility_pct: "30.00" }), null, null),
    factsOf("B", side("B", { total: "9.00", volatility_pct: "20.00" }), null, null),
    factsOf("C", side("C", { total: "5.00", volatility_pct: null }), null, null),
  ];
  const places = (key: string) =>
    placesOf(facts, indicator(key)).map(({ code, place }) => `${place}${code}`);
  it("ordena pelo sentido do indicador, e o empate divide o lugar", () => {
    expect(places("total")).toEqual(["1B", "2A", "2C"]);
    expect(places("volatility")).toEqual(["1B", "2A"]);
  });
  it("a menor queda fica em primeiro", () => {
    const small = factsOf("P", side("P", { values: ["100", "99"] }), null, null);
    expect(placesOf([...facts, small], indicator("drop"))[0].code).toBe("P");
  });
  it("só mostra as linhas em que alguém tem número", () => {
    expect(usedIndicators(facts).map((i) => i.key)).not.toContain("earnings");
  });
});

describe("peersOf", () => {
  const held = [
    { ticker: "HGLG11", asset_class: "fiis" },
    { ticker: "ITSA4", asset_class: "acoes" },
  ] as const;
  const watched = [{ ticker: "MXRF11", asset_class: "fiis" }] as const;
  it("junta os da carteira e os acompanhados do mesmo tipo, com o ativo na frente", () => {
    expect(peersOf("MXRF11", held, watched)).toEqual({
      kind: "fiis",
      codes: ["MXRF11", "HGLG11"],
    });
    expect(peersOf("NADA3", held, watched)).toBeNull();
  });
});

describe("loadFacts", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "getSideBySide").mockImplementation(async (codes, currency) => ({
      currency,
      days: ["2026-12-29"],
      items: codes.map((code) => side(code)),
    }));
    vi.spyOn(api, "listCorporateEvents").mockResolvedValue([]);
  });
  it("pede em lotes de dez e diz qual fonte faltou", async () => {
    vi.spyOn(api, "getCompanyReports").mockRejectedValue(new Error("fora"));
    const funds = vi.spyOn(api, "getFundReports");
    const codes = [..."ABCDEFGHIJKL"].map((letter) => `${letter}AAA3`);
    const loaded = await loadFacts(codes);
    expect(api.getSideBySide).toHaveBeenCalledTimes(2);
    expect(loaded.facts).toHaveLength(12);
    expect(loaded.missing).toEqual(["balanços das empresas"]);
    expect(funds).not.toHaveBeenCalled();
  });
  it("sem ativo, não pede nada", async () => {
    expect((await loadFacts([])).facts).toEqual([]);
    expect(api.getSideBySide).not.toHaveBeenCalled();
  });
});

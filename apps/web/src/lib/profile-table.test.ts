import { describe, expect, it } from "vitest";

import type { AssetProfile, Position } from "./api";
import { missingFields, profileRows } from "./profile-table";

const position = (ticker: string, cost: string, assetClass: Position["asset_class"]) =>
  ({ ticker, total_cost: cost, currency: "BRL", asset_class: assetClass }) as Position;

const profile = (ticker: string, fields: Partial<AssetProfile> = {}): AssetProfile => ({
  ticker,
  asset_class: "acoes",
  currency: "BRL",
  sector: null,
  segment: null,
  manager: null,
  administrator: null,
  region: "nacional",
  region_auto: true,
  cnpj: null,
  legal_name: null,
  ...fields,
});

const positions = [
  position("HGLG11", "600.00", "fiis"),
  position("ITSA4", "300.00", "acoes"),
  position("AAPL34", "100.00", "bdrs"),
  { ...position("VOO", "50.00", "etfs_exterior"), currency: "USD" } as Position,
];
const profiles = [
  profile("HGLG11", {
    asset_class: "fiis",
    sector: "Tijolo",
    segment: "Logística",
    manager: "Pátria",
  }),
  profile("ITSA4", { sector: "Financeiro", segment: "Holdings" }),
  profile("AAPL34", { asset_class: "bdrs", region: "internacional" }),
];

describe("tabela do cadastro", () => {
  it("todos os ativos da moeda, do maior para o menor, com % e o que falta", () => {
    const rows = profileRows({ positions, profiles, currency: "BRL" });

    expect(rows.map((r) => [r.ticker, r.percent, r.missing])).toEqual([
      ["HGLG11", 60, ["administrador"]],
      ["ITSA4", 30, []],
      ["AAPL34", 10, ["setor", "segmento"]],
    ]);
  });

  it("gestora e administrador só faltam em fundos", () => {
    const [, itsa] = profileRows({ positions, profiles, currency: "BRL" });

    expect(itsa.missing).toEqual([]);
    expect(itsa.fundFields).toBe(false);
  });

  it("filtra por classe, por busca e só o que falta", () => {
    expect(
      profileRows({ positions, profiles, currency: "BRL", assetClass: "fiis" }).map(
        (r) => r.ticker,
      ),
    ).toEqual(["HGLG11"]);
    expect(
      profileRows({ positions, profiles, currency: "BRL", search: "itsa" }).map((r) => r.ticker),
    ).toEqual(["ITSA4"]);
    expect(
      profileRows({ positions, profiles, currency: "BRL", onlyMissing: true }).map((r) => r.ticker),
    ).toEqual(["HGLG11", "AAPL34"]);
  });

  it("ordena pelo que mais falta ou pelo código", () => {
    expect(
      profileRows({ positions, profiles, currency: "BRL", sort: "faltando" }).map((r) => r.ticker),
    ).toEqual(["AAPL34", "HGLG11", "ITSA4"]);
    expect(
      profileRows({ positions, profiles, currency: "BRL", sort: "ativo" }).map((r) => r.ticker),
    ).toEqual(["AAPL34", "HGLG11", "ITSA4"]);
  });

  it("ativo sem cadastro ainda aparece, com tudo faltando", () => {
    const rows = profileRows({ positions, profiles: [], currency: "BRL", assetClass: "fiis" });

    expect(rows[0].missing).toEqual(["setor", "segmento", "gestora", "administrador"]);
  });
});

describe("tabela filtrada", () => {
  it("a % é sobre a classe filtrada, como na lista do gráfico", () => {
    const rows = profileRows({
      positions: [...positions, position("XPLG11", "400.00", "fiis")],
      profiles,
      currency: "BRL",
      assetClass: "fiis",
    });

    expect(rows.map((r) => [r.ticker, r.percent])).toEqual([
      ["HGLG11", 60],
      ["XPLG11", 40],
    ]);
  });
});

describe("o que falta por classe", () => {
  it("ETF do exterior tem gestora, mas não administrador brasileiro", () => {
    expect(
      missingFields("etfs_exterior", {
        sector: "Ações",
        segment: "S&P 500",
        manager: "Vanguard",
        administrator: null,
      }),
    ).toEqual([]);
  });

  it("ação, BDR, stock e cripto só precisam de setor e segmento", () => {
    for (const cls of ["acoes", "bdrs", "stocks", "reits", "cripto"] as const) {
      expect(missingFields(cls, undefined)).toEqual(["setor", "segmento"]);
    }
  });

  it("ETF brasileiro e FII pedem gestora e administrador", () => {
    expect(missingFields("etfs", undefined)).toEqual([
      "setor",
      "segmento",
      "gestora",
      "administrador",
    ]);
  });

  it("o acompanhado entra com o mesmo cadastro, sem valor e sem mudar a % dos outros", () => {
    const followed = [
      ...profiles,
      profile("KNRI11", { asset_class: "fiis", watched: true, sector: "Tijolo" }),
      // Já comprado: a linha é a da posição.
      profile("ITSA4", { watched: true }),
    ];
    const rows = profileRows({ positions, profiles: followed, currency: "BRL" });
    expect(rows.map((r) => [r.ticker, r.watched, r.percent])).toEqual([
      ["HGLG11", false, 60],
      ["ITSA4", false, 30],
      ["AAPL34", false, 10],
      ["KNRI11", true, 0],
    ]);
    expect(rows[3].missing).toEqual(["segmento", "gestora", "administrador"]);
  });
});

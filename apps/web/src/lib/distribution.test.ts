import { describe, expect, it } from "vitest";

import {
  brokerAmounts,
  distribution,
  distributionBasis,
  profileMap,
  regionAmounts,
  saysSomething,
  type DistributionInput,
  positionLabel,
} from "./distribution";

const base: DistributionInput = {
  currency: "BRL",
  dimension: "classe",
  positions: [
    {
      ticker: "ITSA4",
      market_value: null,
      total_cost: "1000.00",
      currency: "BRL",
      asset_class: "acoes",
    },
    {
      ticker: "WEGE3",
      market_value: null,
      total_cost: "500.50",
      currency: "BRL",
      asset_class: "acoes",
    },
    {
      ticker: "HGLG11",
      market_value: null,
      total_cost: "800.00",
      currency: "BRL",
      asset_class: "fiis",
    },
    {
      ticker: "AAPL34",
      market_value: null,
      total_cost: "200.00",
      currency: "BRL",
      asset_class: "bdrs",
    },
    {
      ticker: "VOO",
      market_value: null,
      total_cost: "300.00",
      currency: "USD",
      asset_class: "etfs_exterior",
    },
  ],
  holdings: [
    {
      name: "CDB Banco X",
      current_value: "1500.00",
      currency: "BRL",
      asset_class: "renda_fixa",
      is_emergency_reserve: false,
      closed: false,
    },
    {
      name: "Reserva",
      current_value: "9999.00",
      currency: "BRL",
      asset_class: "caixa",
      is_emergency_reserve: true,
      closed: false,
    },
    {
      name: "Encerrado",
      current_value: "0.00",
      currency: "BRL",
      asset_class: "renda_fixa",
      is_emergency_reserve: false,
      closed: true,
    },
  ],
  profiles: {
    ITSA4: { sector: "Financeiro", segment: "Holdings", manager: null, region: "nacional" },
    HGLG11: { sector: null, segment: "Logística", manager: "Pátria", region: "nacional" },
    AAPL34: { sector: null, segment: null, manager: null, region: "internacional" },
  },
};

describe("distribution", () => {
  it("soma por classe na moeda escolhida, sem a reserva nem o encerrado, somas exatas e % arredondada", () => {
    const result = distribution(base);

    expect(result.total).toBe("4000.50");
    expect(result.slices.map((s) => [s.label, s.amount, s.percent])).toEqual([
      ["Ações", "1500.50", 37.5],
      ["Renda fixa", "1500.00", 37.5],
      ["FIIs", "800.00", 20],
      ["BDRs", "200.00", 5],
    ]);
  });

  it("setor e gestora: o que falta cadastrar aparece, e o que é por valor fica junto", () => {
    const sectors = distribution({ ...base, dimension: "setor" });
    const managers = distribution({ ...base, dimension: "gestora" });

    expect(sectors.slices.map((s) => [s.label, s.amount])).toEqual([
      ["Sem setor", "1500.50"],
      ["Renda fixa e outros", "1500.00"],
      ["Financeiro", "1000.00"],
    ]);
    expect(managers.slices.find((s) => s.label === "Pátria")?.amount).toBe("800.00");
    expect(managers.slices.some((s) => s.label === "Não se aplica")).toBe(true);
  });

  it("nacional e internacional pela região do cadastro; investimento por valor pela moeda", () => {
    const result = distribution({ ...base, dimension: "regiao" });

    expect(result.slices.map((s) => [s.label, s.amount])).toEqual([
      ["Nacional", "3800.50"],
      ["Internacional", "200.00"],
    ]);
  });

  it("mais de 6 partes: as 6 maiores e o resto em Outros, que diz quem está nele", () => {
    const positions = Array.from({ length: 9 }, (_, i) => ({
      ticker: `AAAA${i + 3}`,
      market_value: null,
      total_cost: `${(9 - i) * 100}.00`,
      currency: "BRL" as const,
      asset_class: "acoes" as const,
    }));

    const result = distribution({ ...base, holdings: [], positions, dimension: "ativo" });

    expect(result.slices).toHaveLength(7);
    const other = result.slices[6];
    expect([other.label, other.amount, other.other]).toEqual(["Outros", "600.00", true]);
    expect(other.members).toEqual(["AAAA9", "AAAA10", "AAAA11"]);
  });

  it("região escolhida vale; sem escolha, a regra automática da classe e da moeda", () => {
    const result = distribution({
      ...base,
      dimension: "regiao",
      holdings: [],
      profiles: { HGLG11: { sector: null, segment: null, manager: null, region: "internacional" } },
    });

    expect(result.slices.map((s) => [s.label, s.amount])).toEqual([
      ["Nacional", "1500.50"],
      ["Internacional", "1000.00"],
    ]);
  });

  it("até 7 partes aparecem todas, sem um Outros de um item só", () => {
    const positions = Array.from({ length: 7 }, (_, i) => ({
      ticker: `AAAA${i + 3}`,
      market_value: null,
      total_cost: "100.00",
      currency: "BRL" as const,
      asset_class: "acoes" as const,
    }));

    const result = distribution({ ...base, holdings: [], positions, dimension: "ativo" });

    expect(result.slices).toHaveLength(7);
    expect(result.slices.some((s) => s.other)).toBe(false);
  });

  it("sem nada na moeda, sem fatias", () => {
    expect(distribution({ ...base, currency: "USD", positions: [], holdings: [] })).toEqual({
      total: "0.00",
      slices: [],
      parts: [],
      quoted: 0,
      atCost: 0,
    });
  });

  it("usa o valor de mercado e, sem cotação, o custo (a mesma conta dos pesos)", () => {
    const positions = [
      { ...base.positions[0], market_value: "3000.00" },
      { ...base.positions[1], market_value: "0.00" },
      base.positions[2],
      base.positions[4],
    ];

    const result = distribution({ ...base, holdings: [], positions, dimension: "ativo" });

    expect(result.parts.map((p) => [p.label, p.amount])).toEqual([
      ["ITSA4", "3000.00"],
      ["HGLG11", "800.00"],
    ]);
    expect([result.total, result.quoted, result.atCost]).toEqual(["3800.00", 1, 1]);
  });
});

describe("filtro por classe e lista completa", () => {
  it("só FIIs, por ativo", () => {
    const result = distribution({ ...base, dimension: "ativo", assetClass: "fiis" });

    expect(result.total).toBe("800.00");
    expect(result.parts.map((p) => [p.label, p.percent])).toEqual([["HGLG11", 100]]);
  });

  it("a lista traz todas as partes; as que a rosca junta em Outros vêm marcadas", () => {
    const positions = Array.from({ length: 9 }, (_, i) => ({
      ticker: `AAAA${i + 3}`,
      market_value: null,
      total_cost: `${(9 - i) * 100}.00`,
      currency: "BRL" as const,
      asset_class: "acoes" as const,
    }));

    const result = distribution({ ...base, holdings: [], positions, dimension: "ativo" });

    expect(result.parts).toHaveLength(9);
    expect(result.parts.filter((p) => p.folded).map((p) => p.label)).toEqual([
      "AAAA9",
      "AAAA10",
      "AAAA11",
    ]);
  });

  it("a mesma casa com razões sociais diferentes é um grupo só", () => {
    const label = (manager: string) =>
      positionLabel({ ...base.positions[1], asset_class: "fiis" }, "gestora", {
        sector: null,
        segment: null,
        manager,
      });
    expect(label("BTG Pactual Gestora de Recursos Ltda")).toBe("BTG Pactual");
    expect(label("BTG Pactual Serviços Financeiros S/A DTVM")).toBe("BTG Pactual");
  });

  it("gestora e administrador só valem para fundos: ação e BDR são Não se aplica", () => {
    const managers = distribution({ ...base, dimension: "gestora", holdings: [] });

    expect(managers.parts.map((p) => [p.label, p.amount])).toEqual([
      ["Não se aplica", "1700.50"],
      ["Pátria", "800.00"],
    ]);
  });
});

describe("categoria da pessoa", () => {
  const positions = ["SGOV", "MSFT", "AAPL"].map((ticker) => ({
    ticker,
    market_value: "100.00",
    total_cost: "90.00",
    currency: "BRL" as const,
    asset_class: "acoes" as const,
  }));
  const view = (profiles: Parameters<typeof distribution>[0]["profiles"]) =>
    distribution({ ...base, holdings: [], positions, dimension: "categoria", profiles }).parts;
  const named = (category: string | null) => ({
    sector: null,
    segment: null,
    manager: null,
    category,
  });

  it("junta pelo nome que a pessoa deu, e o resto fica Sem categoria", () => {
    const parts = view({ MSFT: named("Tecnologia"), AAPL: named("Tecnologia") });

    expect(parts.map((p) => [p.label, p.amount])).toEqual([
      ["Tecnologia", "200.00"],
      ["Sem categoria", "100.00"],
    ]);
    expect(saysSomething(parts)).toBe(true);
  });

  it("o gráfico só aparece depois da primeira categoria", () => {
    expect(saysSomething(view({ MSFT: named(null) }))).toBe(false);
  });
});

describe("distributionBasis", () => {
  it("diz por qual valor os ativos entraram", () => {
    expect(distributionBasis({ quoted: 3, atCost: 0 })).toBe("Ativos pelo valor de mercado.");
    expect(distributionBasis({ quoted: 0, atCost: 2 })).toBe("Ativos pelo custo (sem cotação).");
    expect(distributionBasis({ quoted: 3, atCost: 1 })).toBe(
      "Ativos pelo valor de mercado; 1 ativo sem cotação entra pelo custo.",
    );
    expect(distributionBasis({ quoted: 3, atCost: 2 })).toBe(
      "Ativos pelo valor de mercado; 2 ativos sem cotação entram pelo custo.",
    );
  });
});

describe("regionAmounts", () => {
  const position = (ticker: string, asset_class: "etfs" | "bdrs" | "stocks", usd = false) => ({
    ticker,
    market_value: "100.00",
    total_cost: "90.00",
    currency: usd ? ("USD" as const) : ("BRL" as const),
    asset_class,
  });
  const item = (ticker: string, region_auto: boolean) => ({
    ticker,
    sector: null,
    segment: null,
    manager: null,
    administrator: null,
    region: "internacional" as const,
    region_auto,
  });

  it("BDR é exterior mesmo em reais, e a região escolhida no cadastro vence a automática", () => {
    const profiles = profileMap([item("IVVB11", false), item("BOVA11", true)]);
    const positions = [
      position("AAPL34", "bdrs"),
      position("IVVB11", "etfs"),
      position("BOVA11", "etfs"),
      position("AAPL", "stocks", true),
    ];
    const input = { positions, holdings: [], profiles };

    expect(regionAmounts({ ...input, currency: "BRL" })).toEqual({
      nacional: "100.00",
      internacional: "200.00",
    });
    expect(regionAmounts({ ...input, currency: "USD" })).toEqual({
      nacional: "0.00",
      internacional: "100.00",
    });
  });
});

describe("por corretora", () => {
  it("divide o valor do ativo e junta a renda fixa pela instituição", () => {
    const { parts, total } = distribution({
      ...base,
      dimension: "corretora",
      positions: [
        {
          ticker: "ITSA4",
          market_value: "1000.00",
          total_cost: "900.00",
          currency: "BRL",
          asset_class: "acoes",
          broker_split: [
            { broker: "XP", pct: "60.0000" },
            { broker: null, pct: "40.0000" },
          ],
        },
        {
          ticker: "HGLG11",
          market_value: "500.00",
          total_cost: "500.00",
          currency: "BRL",
          asset_class: "fiis",
        },
      ],
      holdings: [{ ...base.holdings[0], current_value: "300.00", institution: "XP" }],
    });

    expect(parts.map((p) => [p.label, p.amount])).toEqual([
      ["Sem corretora", "900.00"],
      ["XP", "900.00"],
    ]);
    expect(total).toBe("1800.00");
  });

  it("não perde centavo no arredondamento", () => {
    const thirds = ["33.3333", "33.3333", "33.3333"].map((pct, i) => ({ broker: `B${i}`, pct }));

    expect(brokerAmounts("100.00", thirds).map((p) => p.amount)).toEqual([
      "33.34",
      "33.33",
      "33.33",
    ]);
  });
});

it("a visão que só diz 'não se aplica' ou 'renda fixa e outros' não aparece", () => {
  expect(saysSomething([{ label: "Não se aplica" }, { label: "Renda fixa e outros" }])).toBe(false);
  expect(saysSomething([{ label: "Não se aplica" }, { label: "Sem gestora" }])).toBe(true);
});

import { describe, expect, it } from "vitest";

import { distribution, type DistributionInput } from "./distribution";

const base: DistributionInput = {
  currency: "BRL",
  dimension: "classe",
  positions: [
    { ticker: "ITSA4", total_cost: "1000.00", currency: "BRL", asset_class: "acoes" },
    { ticker: "WEGE3", total_cost: "500.50", currency: "BRL", asset_class: "acoes" },
    { ticker: "HGLG11", total_cost: "800.00", currency: "BRL", asset_class: "fiis" },
    { ticker: "AAPL34", total_cost: "200.00", currency: "BRL", asset_class: "bdrs" },
    { ticker: "VOO", total_cost: "300.00", currency: "USD", asset_class: "etfs_exterior" },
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
    expect(managers.slices.some((s) => s.label === "Sem gestora")).toBe(true);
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
    });
  });
});

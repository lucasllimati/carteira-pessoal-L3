import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { HoldingGrowth, RealPoint } from "@/lib/api";

import { chartPoints, HoldingGrowthChart } from "./holding-growth";

const REAL: RealPoint = {
  day: "2023-03-01",
  value: "1200.00",
  source: "balance",
  projected: "1250.00",
  gap: "-50.00",
  gap_pct: "-4.00",
};
const GROWTH: HoldingGrowth = {
  today: "2026-11-16",
  points: [
    { day: "2020-03-02", value: "1000.00" },
    { day: "2026-11-16", value: "1800.00" },
    { day: "2029-01-02", value: "2200.00" },
  ],
  reals: [REAL],
};

const html = (
  growth: HoldingGrowth,
  props: Partial<Parameters<typeof HoldingGrowthChart>[0]> = {},
) =>
  renderToStaticMarkup(
    <HoldingGrowthChart growth={growth} currency="BRL" hidden={false} {...props} />,
  )
    .replace(/<[^>]+>/g, "")
    .replace(/\u00a0/g, " ");

describe("real × projetado", () => {
  it("junta a curva e os saldos em ordem de data", () => {
    const points = chartPoints(GROWTH, "BRL", false);

    expect(points.map((p) => [p.key, p.curve, p.real?.value])).toEqual([
      ["2020-03-02", 1000, undefined],
      ["2023-03-01", 1250, 1200],
      ["2026-11-16", 1800, undefined],
      ["2029-01-02", 2200, undefined],
    ]);
  });

  it("diz quanto o real ficou abaixo ou acima", () => {
    expect(html(GROWTH)).toContain("R$ 50,00 a menos que o projetado");
    const above = { ...REAL, gap: "10.00", gap_pct: "0.80" };
    expect(html({ ...GROWTH, reals: [above] })).toContain("R$ 10,00 a mais que o projetado");
    const same = { ...REAL, gap: "0.00", gap_pct: "0.00" };
    expect(html({ ...GROWTH, reals: [same] })).toContain("bateu");
  });

  it("sem saldo informado, ensina a comparar", () => {
    expect(html({ ...GROWTH, reals: [] })).toContain("Atualizar saldo");
  });

  it("depois do vencimento não compara", () => {
    const late = { ...REAL, projected: null, gap: null, gap_pct: null };
    expect(html({ ...GROWTH, reals: [late] })).toContain("Já passou do vencimento");
  });

  it("com os valores ocultos não mostra número nem se foi melhor ou pior", () => {
    const text = html(GROWTH, { hidden: true });

    for (const secret of ["1.200", "1.250", "50,00", "4,00", "a menos", "1,8"]) {
      expect(text).not.toContain(secret);
    }
  });

  it("explica o preço do Tesouro e o cupom só quando é o caso", () => {
    expect(html(GROWTH, { bond: "selic" })).not.toContain("juros do mercado");
    expect(html(GROWTH, { bond: "ipca" })).toContain("juros do mercado");
    expect(html(GROWTH, { bond: "ipca" })).not.toContain("a cada seis meses");
    expect(html(GROWTH, { bond: "ipca_juros" })).toContain("a cada seis meses");
  });
});

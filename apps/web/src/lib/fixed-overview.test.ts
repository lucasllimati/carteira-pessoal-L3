import { describe, expect, it } from "vitest";

import type { Holding } from "./api";
import { fixedGroups, nextGains, typeOf, yieldRows } from "./fixed-overview";

const holding = (over: Partial<Holding>): Holding =>
  ({
    id: "x",
    name: "Investimento",
    asset_class: "renda_fixa",
    currency: "BRL",
    institution: "Banco A",
    current_value: "1000.00",
    closed: false,
    maturity_date: null,
    rate_label: null,
    ...over,
  }) as Holding;
const rate = (annual_pct: string) =>
  ({ value_today: null, at_maturity: null, annual_pct }) as Holding["projection"];
const TODAY = "2026-12-29";

describe("a renda fixa num olhar só", () => {
  it("diz o tipo pelo cadastro e, sem ele, pelo nome", () => {
    expect(typeOf(holding({ is_box: true, name: "CDB viagem" }))).toBe("Caixinhas");
    expect(typeOf(holding({ asset_class: "tesouro" }))).toBe("Tesouro Direto");
    expect(typeOf(holding({ name: "CDB Banco X" }))).toBe("CDB e RDB");
    expect(typeOf(holding({ name: "LCA Banco Y" }))).toBe("LCI, LCA e isentos");
    expect(typeOf(holding({ tax_regime: "exempt" }))).toBe("LCI, LCA e isentos");
    expect(typeOf(holding({ name: "Debênture Z" }))).toBe("Outra renda fixa");
  });

  it("separa por tipo, banco e prazo, do maior para o menor, só em reais e aberto", () => {
    const all = [
      holding({ id: "a", is_box: true, current_value: "3000.00" }),
      holding({ id: "b", name: "CDB", institution: "banco a", maturity_date: "2027-01-10" }),
      holding({ id: "c", currency: "USD" }),
      holding({ id: "d", closed: true }),
    ];
    expect(fixedGroups(all, "type", TODAY).map((g) => [g.label, g.total, g.percent])).toEqual([
      ["Caixinhas", "3000.00", 75],
      ["CDB e RDB", "1000.00", 25],
    ]);
    expect(fixedGroups(all, "bank", TODAY)).toHaveLength(1);
    expect(fixedGroups(all, "when", TODAY).map((g) => g.label)).toEqual([
      "Sem vencimento informado",
      "Em até 30 dias",
    ]);
  });

  it("ordena pelo que mais rende e conta os sem taxa", () => {
    const { rows, missing } = yieldRows([
      holding({ id: "a", projection: rate("10.00") }),
      holding({ id: "b", projection: rate("15.00") }),
      holding({ id: "c" }),
    ]);
    expect(rows.map((r) => r.holding.id)).toEqual(["b", "a"]);
    // 1.000 × (1,15^(1/12) − 1)
    expect(rows[0].month).toBe("11.71");
    expect(missing.map((h) => h.id)).toEqual(["c"]);
  });

  it("em 12 meses soma a taxa do ano, e o que vence para de render", () => {
    const year = nextGains([holding({ projection: rate("12.00") })], TODAY);
    expect(year.months[0].month).toBe("2027-01");
    expect(Number(year.total)).toBeCloseTo(120, 0);
    const short = nextGains(
      [holding({ projection: rate("12.00"), maturity_date: "2027-02-15" })],
      TODAY,
    );
    expect(short.months.map((m) => m.total !== "0.00").filter(Boolean)).toHaveLength(2);
  });
});

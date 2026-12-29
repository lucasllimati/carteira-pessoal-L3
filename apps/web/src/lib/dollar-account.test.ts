import { describe, expect, it } from "vitest";

import type { Conversion, DollarPoint } from "./api";
import { averagePaid, chartLines, conversionCosts, preview } from "./dollar-account";

export const conversion = (over: Partial<Conversion> = {}): Conversion => ({
  id: "c1",
  converted_on: "2025-03-08",
  side: "buy",
  brl: "5600.00",
  usd: "1000.00",
  iof: "60.00",
  fee: "50.00",
  institution: "Nomad",
  entry_id: null,
  paid_rate: "5.6000",
  official_rate: "5.4000",
  cost: "200.00",
  spread: "90.00",
  ...over,
});

const point = (date: string, over: Partial<DollarPoint> = {}): DollarPoint => ({
  date,
  official: "5.4000",
  put_usd: "1000.00",
  put_brl: "5600.00",
  worth_usd: "1000.00",
  worth_brl: "5400.00",
  iof: "60.00",
  fee: "0.00",
  spread: null,
  withheld: "0.00",
  tax: null,
  ...over,
});

describe("dólar médio e custos", () => {
  it("pesa cada compra pelos dólares dela e não conta a volta", () => {
    const small = conversion({ brl: "600.00", usd: "100.00" });
    const back = conversion({ side: "sell", brl: "900.00", usd: "100.00" });
    expect(averagePaid([conversion(), small, back])).toBe("5.6364");
    expect(averagePaid([back])).toBeNull();
  });

  it("não inventa o câmbio quando falta a PTAX de uma", () => {
    expect(conversionCosts([conversion()])).toEqual({
      iof: "60.00",
      fee: "50.00",
      spread: "90.00",
    });
    expect(conversionCosts([conversion(), conversion({ spread: null })]).spread).toBeNull();
  });
});

describe("prévia do formulário", () => {
  const form = { brl: "5600", usd: "1000", iof: "60", fee: "50" };
  it("tira o IOF e a taxa do que saiu, e soma na volta", () => {
    expect(preview({ side: "buy", ...form })).toEqual({ paid: "5.6000", quoted: "5.4900" });
    expect(preview({ side: "sell", ...form })).toEqual({ paid: "5.6000", quoted: "5.7100" });
  });
  it("espera os valores fazerem sentido", () => {
    expect(preview({ side: "buy", ...form, usd: "0" })).toBeNull();
    expect(preview({ side: "buy", ...form, iof: null })).toBeNull();
    expect(preview({ side: "buy", ...form, iof: "5600" })).toBeNull();
  });
});

describe("linhas do gráfico", () => {
  const points = [point("2025-03-07"), point("2025-03-10"), point("2025-03-11")];

  it("a conversão do fim de semana cai no próximo dia do gráfico", () => {
    const [official, paid] = chartLines("rate", "BRL", points, [conversion()], false);
    expect(official.values).toEqual([5.4, 5.4, 5.4]);
    expect(paid).toMatchObject({ dots: true, values: [null, 5.6, null] });
  });

  it("a linha zerada ou sem dado não aparece, e a cor é de cada uma", () => {
    const lines = chartLines("costs", "USD", points, [], false);
    expect(lines.map((s) => s.key)).toEqual(["iof"]);
    const taxed = points.map((p) => ({ ...p, tax: "10.00" }));
    const both = chartLines("costs", "BRL", taxed, [], false);
    expect(both.map((s) => s.color)).toEqual(["var(--cat-1)", "var(--cat-5)"]);
  });

  it("com os valores ocultos, nem o texto do que a pessoa pagou aparece", () => {
    const [, paid] = chartLines("rate", "BRL", points, [conversion()], true);
    expect(paid.texts[1]).not.toContain("5,6");
    const [worth] = chartLines("value", "BRL", points, [], true);
    expect(worth.texts.join("")).not.toMatch(/\d/);
  });
});

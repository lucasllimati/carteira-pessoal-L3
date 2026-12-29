import { describe, expect, it } from "vitest";

import { liquidityOf, squeeze } from "./liquidity";

const held = (patch: object) => ({
  name: "CDB",
  asset_class: "renda_fixa" as const,
  currency: "BRL" as const,
  current_value: "100.00",
  closed: false,
  is_emergency_reserve: false,
  maturity_date: null,
  is_box: false,
  ...patch,
});
const base = {
  cash: "1000.00",
  cards: "-300.00",
  reserve: { current_value: "5000.00", locked_value: "1000.00" },
  stocks: "2000.00",
  abroad: "500.00",
  today: "2026-12-29",
};

describe("dinheiro por prazo", () => {
  it("separa o que é de hoje, de dias, sem prazo e travado, sem contar a reserva duas vezes", () => {
    const found = liquidityOf({
      ...base,
      holdings: [
        held({ is_box: true }),
        held({ asset_class: "tesouro", maturity_date: "2035-05-15" }),
        held({}),
        held({ name: "LCI", maturity_date: "2027-06-01" }),
        held({ maturity_date: "2026-12-01" }),
        held({ closed: true }),
        held({ is_emergency_reserve: true }),
        held({ currency: "USD" }),
      ],
    });
    expect(found).toMatchObject({
      now: "5100.00",
      stocks: "2500.00",
      otherDays: "200.00",
      unknown: "100.00",
      locked: "1100.00",
      debts: "300.00",
      available: "7500.00",
      total: "8700.00",
    });
    expect(found.list.map((item) => item.name)).toEqual(["LCI", "Parte da reserva"]);
  });
});

describe("teste de aperto", () => {
  const flow = { income: "1000.00", expense: "900.00" };
  const money = { now: "1000.00", stocks: "1000.00", otherDays: "0.00", debts: "0.00" };
  const calm = { incomeCut: 0, expenseUp: 0, marketDrop: 0, months: 6 };

  it("se ainda sobra, não gasta nada", () => {
    expect(squeeze(flow, money, calm)).toMatchObject({ gap: "-100.00", verdict: "surplus" });
  });

  it("usa primeiro o de hoje e depois a bolsa já com a queda", () => {
    const test = { ...calm, incomeCut: 3000, marketDrop: 5000 };
    // Falta 200 por mês: 1.200 em 6 meses.
    expect(squeeze(flow, money, test)).toMatchObject({
      gap: "200.00",
      needed: "1200.00",
      fromNow: "1000.00",
      fromDays: "200.00",
      missing: "0.00",
      runway: "7.5",
      verdict: "days",
    });
  });

  it("diz quanto falta quando nada cobre, e a fatura sai antes", () => {
    const test = { ...calm, incomeCut: 10000 };
    expect(squeeze(flow, { ...money, debts: "1500.00" }, test)).toMatchObject({
      needed: "5400.00",
      fromNow: "0.00",
      fromDays: "500.00",
      missing: "4900.00",
      verdict: "short",
    });
  });

  it("conta no negativo não some da conta", () => {
    const test = { ...calm, incomeCut: 10000 };
    const found = squeeze(flow, { ...money, now: "-200.00" }, test);
    expect(found.fromDays).toBe("800.00");
  });
});

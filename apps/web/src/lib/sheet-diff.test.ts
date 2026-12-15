import { describe, expect, it } from "vitest";

import type { SheetIncome, SheetTrade } from "./api";
import { describeIncome, describeTrade, diffIncome, diffTrade } from "./sheet-diff";

const hglg: SheetTrade = {
  trade_date: "2020-03-10",
  ticker: "HGLG11",
  side: "buy",
  quantity: "10",
  unit_price: "150.25",
  fees: "0.00",
  currency: "BRL",
};

describe("diffTrade", () => {
  it("mostra só o que mudou", () => {
    expect(diffTrade(hglg, { ...hglg, quantity: "100" })).toEqual([
      { label: "Quantidade", before: "10", after: "100" },
    ]);
  });

  it("não mostra dois textos iguais quando a diferença está nas últimas casas", () => {
    const [change] = diffTrade(
      { ...hglg, quantity: "0.1234567891" },
      { ...hglg, quantity: "0.1234567892" },
    );
    expect(change?.before).not.toBe(change?.after);
  });

  it("nada mudou: lista vazia", () => {
    expect(diffTrade(hglg, { ...hglg })).toEqual([]);
  });
});

it("descreve o lançamento em uma frase", () => {
  expect(describeTrade(hglg).replace(/\u00a0/g, " ")).toBe(
    "Compra de 10 a R$ 150,25 em 10/03/2020",
  );
});

const perShare: SheetIncome = {
  pay_date: "2021-02-12",
  ex_date: "2021-01-29",
  ticker: "HGLG11",
  kind: "rendimento",
  per_share: "1.1",
  amount: null,
  quantity: null,
  currency: "BRL",
};
const plainText = (text: string) => text.replace(/\u00a0/g, " ");

describe("proventos", () => {
  it("por cota: só o valor por cota muda", () => {
    const [change, ...rest] = diffIncome(perShare, { ...perShare, per_share: "2.5" });
    expect(rest).toEqual([]);
    expect(change?.label).toBe("Por cota");
    expect(plainText(change?.after ?? "")).toBe("R$ 2,50");
  });

  it("de por cota para o total digitado", () => {
    const changes = diffIncome(perShare, { ...perShare, per_share: null, amount: "13.37" });
    expect(changes.map((c) => [c.label, plainText(c.after)])).toEqual([
      ["Por cota", "vazio"],
      ["Total", "R$ 13,37"],
    ]);
    expect(changes[1]?.before).toBe("calculado pela posição na data com");
  });

  it("descreve os dois jeitos", () => {
    expect(plainText(describeIncome(perShare))).toBe(
      "Rendimento de R$ 1,10 por cota, pago em 12/02/2021",
    );
    expect(
      plainText(describeIncome({ ...perShare, kind: "jcp", per_share: null, amount: "32.50" })),
    ).toBe("JCP de R$ 32,50, pago em 12/02/2021");
  });
});

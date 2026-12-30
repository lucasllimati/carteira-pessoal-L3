import { describe, expect, it } from "vitest";

import type { IncomeEventItem } from "./api";
import { incomeNames, NO_PICKS, outlookOf, picked, receivedSums } from "./income-picks";
import { outlookAsset, outlookMonth } from "./income-projection-fixture";

const FII = { ticker: "HGLG11", classKey: "fiis", kind: "rendimento" } as const;

describe("picked", () => {
  it("lista vazia deixa passar tudo; cada lista escolhida precisa bater", () => {
    expect(picked(NO_PICKS, FII)).toBe(true);
    expect(picked({ ...NO_PICKS, classes: ["fiis"], tickers: ["HGLG11"] }, FII)).toBe(true);
    expect(picked({ ...NO_PICKS, classes: ["fiis"], tickers: ["ITSA4"] }, FII)).toBe(false);
  });

  it("sem o tipo, como na projeção, o tipo não decide", () => {
    const jcp = { ...NO_PICKS, kinds: ["jcp" as const] };
    expect(picked(jcp, FII)).toBe(false);
    expect(picked(jcp, { ticker: "HGLG11", classKey: "fiis" })).toBe(true);
  });
});

describe("incomeNames", () => {
  it("junta o recibo no principal e usa a classe do provento antes da posição", () => {
    const names = incomeNames(
      [
        {
          ticker: "KNRI11",
          currency: "BRL",
          last_12_months: "0.00",
          total: "0.00",
          current_12_months: "0.00",
          yield_on_cost: null,
          class_key: "minha",
          parts: [{ ticker: "KNRI13", total: "1.00" }],
        },
      ],
      [
        { ticker: "KNRI11", asset_class: "fiis" },
        { ticker: "ITSA4", asset_class: "acoes" },
      ],
    );
    expect(names.mainOf("KNRI13")).toBe("KNRI11");
    expect(names.classOf("KNRI11")).toBe("minha");
    expect(names.classOf("ITSA4")).toBe("acoes");
    expect(names.classOf("VEND3")).toBe("outros");
  });
});

describe("outlookOf", () => {
  it("refaz os totais do mês só com os ativos escolhidos", () => {
    const month = outlookMonth(
      "2027-01",
      outlookAsset({ expected: "10.00", low: "5.00" }),
      outlookAsset({ ticker: "HGLG11", announced: "7.00", expected: "7.00", low: "7.00" }),
    );
    const [only] = outlookOf([month], (ticker) => ticker === "HGLG11");
    expect(only).toMatchObject({ expected: "7.00", low: "7.00", announced: "7.00" });
    expect(only.assets).toHaveLength(1);
  });
});

describe("receivedSums", () => {
  it("separa mês, ano, 12 meses fechados, total e o que ainda vem", () => {
    const paid = (pay_date: string, amount: string) => ({ pay_date, amount }) as IncomeEventItem;
    expect(
      receivedSums(
        [
          paid("2025-02-28", "1.00"),
          paid("2025-03-01", "2.00"),
          paid("2026-02-10", "4.00"),
          paid("2026-03-05", "8.00"),
          paid("2026-03-20", "16.00"),
        ],
        "2026-03-15",
      ),
    ).toEqual({
      thisMonth: "8.00",
      thisYear: "12.00",
      lastYear: "3.00",
      closedYear: "6.00",
      total: "15.00",
      upcoming: "16.00",
    });
  });
});

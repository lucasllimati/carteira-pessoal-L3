import { describe, expect, it } from "vitest";

import type { IncomeEventItem, IncomeOutlookAsset, IncomeOutlookMonth } from "./api";
import { incomeMonth } from "./income-month";

const TODAY = "2027-01-10";
const event = (ticker: string, pay_date: string, amount: string) =>
  ({ ticker, pay_date, amount }) as IncomeEventItem;
const asset = (ticker: string, changes: Partial<IncomeOutlookAsset>) =>
  ({
    ticker,
    recorded: "0.00",
    estimated: "0.00",
    announced: "0.00",
    expected: "0.00",
    low: "0.00",
    per_share: null,
    ...changes,
  }) as IncomeOutlookAsset;
const left = (...assets: IncomeOutlookAsset[]) =>
  ({ month: "2027-01", assets }) as IncomeOutlookMonth;

describe("incomeMonth", () => {
  it("separa o que caiu, o confirmado e a projeção, do maior para o menor", () => {
    const found = incomeMonth(
      [
        event("AAAA11", "2027-01-08", "50.00"),
        event("BBBB11", "2027-01-15", "70.00"),
        event("AAAA11", "2026-12-08", "49.00"),
      ],
      left(
        asset("BBBB11", { estimated: "70.00", expected: "70.00" }),
        asset("CCCC11", { announced: "10.00", expected: "30.00" }),
      ),
      TODAY,
    );

    expect(found).toMatchObject({
      received: "50.00",
      sure: "80.00",
      guess: "20.00",
      total: "150.00",
    });
    expect(found.assets.map((a) => [a.ticker, a.total, a.days])).toEqual([
      ["BBBB11", "70.00", ["2027-01-15"]],
      ["AAAA11", "50.00", []],
      ["CCCC11", "30.00", []],
    ]);
  });

  it("junta o código que trocou de nome e aceita o mês sem projeção", () => {
    const found = incomeMonth(
      [event("VELH11", "2027-01-08", "5.00")],
      undefined,
      TODAY,
      () => "NOVO11",
    );
    expect(found.assets.map((a) => a.ticker)).toEqual(["NOVO11"]);
    expect(found.total).toBe("5.00");
    expect(incomeMonth([], undefined, TODAY).assets).toEqual([]);
  });
});

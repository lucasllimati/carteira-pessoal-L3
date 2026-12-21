import { describe, expect, it } from "vitest";

import type { IncomeAnalysis, IncomeGroup } from "./api";
import { codeChoices, hasSubscriptionCodes, originLabel, originSummary } from "./income-origin";

const CODES: IncomeAnalysis["available_codes"] = [
  { code: "HGLG11", main: "HGLG11" },
  { code: "ITSA4", main: "ITSA4" },
  { code: "KNRI13", main: "KNRI11" },
  { code: "KNRI11", main: "KNRI11" },
  { code: "KNRI12", main: "KNRI11" },
];

function group(key: string, total: string, share: string, currency = "BRL"): IncomeGroup {
  return {
    key,
    currency: currency as IncomeGroup["currency"],
    total,
    monthly_average: "0.00",
    share_pct: share,
    months_paid: 1,
  };
}

describe("hasSubscriptionCodes", () => {
  it("só há o que separar quando algum código conta com outro", () => {
    expect(hasSubscriptionCodes(CODES)).toBe(true);
    expect(hasSubscriptionCodes(CODES.filter((o) => o.code === o.main))).toBe(false);
    expect(hasSubscriptionCodes([])).toBe(false);
  });
});

describe("codeChoices", () => {
  it("lista a família do ativo escolhido, o principal primeiro", () => {
    expect(codeChoices(CODES, ["KNRI11"], [])).toEqual(["KNRI11", "KNRI12", "KNRI13"]);
  });

  it("não oferece código onde o grupo só tem um", () => {
    expect(codeChoices(CODES, ["ITSA4", "HGLG11"], [])).toEqual([]);
  });

  it("sem ativo escolhido não lista nada", () => {
    expect(codeChoices(CODES, [], [])).toEqual([]);
  });

  it("mantém a família à vista enquanto houver um código escolhido", () => {
    expect(codeChoices(CODES, [], ["KNRI13"])).toEqual(["KNRI11", "KNRI12", "KNRI13"]);
  });
});

describe("originSummary", () => {
  const data = {
    available_codes: CODES,
    by_origin: [group("main", "30.00", "78.13"), group("subscription", "8.40", "21.88")],
    by_code: [
      group("KNRI11", "30.00", "78.13"),
      group("KNRI13", "5.40", "14.06"),
      group("KNRI12", "3.00", "7.81"),
      group("KNRI13", "1.00", "1.00", "USD"),
    ],
  };

  it("separa o normal da subscrição e diz de quais códigos veio", () => {
    expect(originSummary(data, "BRL")).toEqual({
      normal: { total: "30.00", share: "78.13" },
      subscription: { total: "8.40", share: "21.88" },
      codes: ["KNRI12", "KNRI13"],
    });
  });

  it("sem subscrição no período, não há o que mostrar", () => {
    expect(originSummary({ ...data, by_origin: [group("main", "30.00", "100.00")] }, "BRL")).toBe(
      null,
    );
    expect(originSummary(data, "USD")).toBe(null);
  });

  it("só subscrição (filtrado por um recibo): o normal é zero", () => {
    const only = { ...data, by_origin: [group("subscription", "5.40", "100.00")] };
    expect(originSummary(only, "BRL")?.normal).toEqual({ total: "0.00", share: "0.00" });
  });
});

describe("originLabel", () => {
  it("dá nome às duas origens", () => {
    expect(originLabel("main")).toBe("Rendimento normal");
    expect(originLabel("subscription")).toBe("Subscrição");
  });
});

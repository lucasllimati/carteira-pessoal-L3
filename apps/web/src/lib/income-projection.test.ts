import { describe, expect, it } from "vitest";

import type { IncomeProjectionBasis } from "./api";
import { assetsOutlook, basisText, checkSummary, projectedPart } from "./income-projection";
import { outlookAsset, outlookMonth } from "./income-projection-fixture";

const paid = (over: Partial<IncomeProjectionBasis>): IncomeProjectionBasis => ({
  basis: "last_year",
  normal: "0.60",
  low: "0.20",
  eventual: "0",
  low_month: "2024-06",
  ...over,
});

describe("assetsOutlook", () => {
  it("soma os meses por ativo e só compara onde há valor certo e projeção", () => {
    const found = assetsOutlook([
      outlookMonth(
        "2027-01",
        outlookAsset({ announced: "45.00", expected: "45.00", low: "45.00", projected: "50.00" }),
        outlookAsset({ ticker: "HGLG11", expected: "99.00", low: "90.00", projected: "99.00" }),
      ),
      outlookMonth(
        "2027-02",
        outlookAsset({ expected: "50.00", low: "10.00", projected: "50.00" }),
      ),
    ]);

    expect(found.map((a) => a.ticker)).toEqual(["HGLG11", "ITSA4"]);
    expect(found[0].against).toBeNull();
    expect(found[1]).toMatchObject({
      announced: "45.00",
      projected: "50.00",
      expected: "95.00",
      low: "55.00",
      against: { projected: "50.00", certain: "45.00", difference: "-5.00" },
    });
  });
});

it("a parte projetada desconta o que já é certo", () => {
  const asset = outlookAsset({ recorded: "3.00", expected: "10.00", low: "5.00" });

  expect(projectedPart(asset, "normal")).toBe("7.00");
  expect(projectedPart(asset, "low")).toBe("2.00");
});

describe("basisText", () => {
  const why = (over: Partial<IncomeProjectionBasis>, mode: "normal" | "low" = "normal") =>
    basisText("2027-03", outlookAsset({ per_share: paid(over) }), mode);

  it("diz de onde saiu cada projeção", () => {
    expect(why({})).toMatch(/^repete mar.*26$/);
    expect(why({}, "low")).toMatch(/^menor valor em 3 anos, de jun.*24$/);
    expect(why({ basis: "once" })).toContain("único ano");
    expect(why({ basis: "recent" })).toContain("12 meses");
    expect(why({ basis: "eventual", low_month: null }, "low")).toContain("só pagou neste mês");
    expect(why({ eventual: "1.2" })).toContain("excesso é eventual");
    expect(basisText("2027-03", outlookAsset(), "normal")).toBeNull();
  });
});

it("soma os meses conferidos", () => {
  const month = { month: "2026-11", currency: "BRL" as const, assets: [] };

  expect(
    checkSummary([
      { ...month, projected: "100.00", low: "80.00", received: "90.00" },
      { ...month, projected: "100.00", low: "80.00", received: "90.00" },
    ]),
  ).toEqual({ projected: "200.00", low: "160.00", received: "180.00", difference: "-10.00" });
  expect(checkSummary([])).toBeNull();
});

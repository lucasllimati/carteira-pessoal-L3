import { describe, expect, it } from "vitest";

import { expiry, rewardAmount, yearResult } from "./rewards";

describe("cashback, pontos e milhas", () => {
  it("mostra cada saldo na unidade dele", () => {
    expect(rewardAmount("points", "12000.00", false)).toBe("12.000 pontos");
    expect(rewardAmount("miles", "3000.00", false)).toBe("3.000 milhas");
    expect(rewardAmount("cashback", "10.55", false).replace(/\s/g, " ")).toBe("R$ 10,55");
    expect(rewardAmount("points", "12000.00", true)).not.toContain("12");
  });

  it("avisa dois meses antes de vencer", () => {
    expect(expiry("2027-02-23", "2026-12-25")).toEqual({
      text: "vence em 60 dias",
      urgent: true,
      past: false,
    });
    expect(expiry("2027-02-24", "2026-12-25").urgent).toBe(false);
    expect(expiry("2026-12-25", "2026-12-25").text).toBe("vence hoje");
    expect(expiry("2026-12-26", "2026-12-25").text).toBe("vence amanhã");
    expect(expiry("2026-12-24", "2026-12-25")).toMatchObject({ text: "já venceu", past: true });
  });

  it("compara o que voltou com a anuidade", () => {
    expect(yearResult({ result_year: 2026, returned: "300.00", fee: "480.00" })).toEqual({
      year: 2026,
      net: "-180.00",
    });
    expect(yearResult({ result_year: null, returned: null, fee: null })).toBeNull();
  });
});

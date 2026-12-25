import { describe, expect, it } from "vitest";

import type { ReturnsPoint } from "./api";
import { blend, mixText, readMix } from "./reference-mix";

const point = (cdi: string | null, ibovespa: string | null) =>
  ({ cdi, ibovespa, ipca: null, dollar: null, sp500: null }) as ReturnsPoint;

describe("carteira de referência", () => {
  it("mistura os índices pelos pesos do começo do período", () => {
    const points = [point("100.0000", "100.0000"), point("110.0000", "90.0000")];

    expect(blend(points, { cdi: 40, ibovespa: 60 })).toEqual(["100.0000", "98.0000"]);
  });

  it("um dia sem dado repete o último, e sem dado no começo não há mistura", () => {
    const late = [point("100.0000", "100.0000"), point("110.0000", null)];

    expect(blend(late, { cdi: 50, ibovespa: 50 })).toEqual(["100.0000", "105.0000"]);
    expect(blend([point("100.0000", null)], { ibovespa: 100 })).toEqual([null]);
    expect(blend(late, {})).toEqual([null, null]);
  });

  it("só aceita pesos inteiros que somam 100", () => {
    expect(readMix('{"cdi":40,"ibovespa":60}')).toEqual({ cdi: 40, ibovespa: 60 });
    for (const bad of [
      null,
      "x",
      "3",
      '{"cdi":40}',
      '{"cdi":-1,"ibovespa":101}',
      '{"cdi":"100"}',
    ]) {
      expect(readMix(bad)).toBeNull();
    }
  });

  it("descreve a mistura", () => {
    expect(mixText({ ibovespa: 60, cdi: 40 })).toBe("40% CDI + 60% Ibovespa");
  });
});

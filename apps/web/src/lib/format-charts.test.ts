import { describe, expect, it } from "vitest";

import { formatCompactMoney, formatMonth, formatMonthLong, toChartNumber } from "./format";

describe("formatos de gráfico", () => {
  it("formata meses", () => {
    expect(formatMonth("2026-10")).toBe("out/26");
    expect(formatMonthLong("2026-01")).toBe("janeiro de 2026");
  });

  it("encurta valores e respeita ocultar", () => {
    expect(formatCompactMoney(12500, "BRL")).toMatch(/12,5\s?mil/);
    expect(formatCompactMoney(12500, "BRL", true)).toBe("•••••");
  });

  it("converte string decimal só para desenhar", () => {
    expect(toChartNumber("12.34")).toBe(12.34);
    expect(toChartNumber("abc")).toBe(0);
  });
});

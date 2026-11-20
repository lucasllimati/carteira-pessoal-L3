import { describe, expect, it } from "vitest";

import type { MarketIndicator } from "./api";
import { changeSuffix, formatIndicator } from "./market";

function indicator(
  kind: MarketIndicator["kind"],
  unit: string,
  value: string | null,
): MarketIndicator {
  return { key: "k", label: "L", kind, unit, value, day_change_pct: null, as_of: null };
}

const clean = (text: string) => text.replace(/ /g, " ");

describe("formatIndicator", () => {
  it("moeda com até 4 casas e o símbolo antes", () => {
    expect(clean(formatIndicator(indicator("currency", "R$", "5.4321")))).toBe("R$ 5,4321");
    expect(clean(formatIndicator(indicator("currency", "R$", "5.4000")))).toBe("R$ 5,40");
  });

  it("índice em pontos, sem casas", () => {
    expect(clean(formatIndicator(indicator("index", "pts", "128543.67")))).toBe("128.544 pts");
  });

  it("commodity com 2 casas e cripto sem casas", () => {
    expect(clean(formatIndicator(indicator("commodity", "US$", "82.1")))).toBe("US$ 82,10");
    expect(clean(formatIndicator(indicator("crypto", "US$", "98123.45")))).toBe("US$ 98.123");
  });

  it("sem valor mostra um traço", () => {
    expect(formatIndicator(indicator("index", "pts", null))).toBe("—");
  });
});

describe("changeSuffix", () => {
  const now = new Date("2026-11-19T15:00:00Z"); // 12h em Brasília

  it("pregão de hoje em Brasília diz hoje", () => {
    expect(changeSuffix("2026-11-19T13:30:00Z", now)).toBe("hoje");
  });

  it("último pregão de outro dia diz a data", () => {
    expect(changeSuffix("2026-11-14T21:00:00Z", now)).toBe("em 14/11");
  });

  it("usa o dia de Brasília, não o UTC", () => {
    // 01h UTC do dia 19 ainda é 18/11 em Brasília.
    expect(changeSuffix("2026-11-19T01:00:00Z", now)).toBe("em 18/11");
  });

  it("sem data, diz hoje", () => {
    expect(changeSuffix(null, now)).toBe("hoje");
  });
});

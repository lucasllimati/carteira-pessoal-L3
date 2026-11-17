import { describe, expect, it } from "vitest";

import { parseDecimalInput, todayIso } from "./forms";

describe("parseDecimalInput", () => {
  it("aceita o padrão brasileiro e o com ponto", () => {
    expect(parseDecimalInput("1.234,56", 2)).toBe("1234.56");
    expect(parseDecimalInput("1234,5", 2)).toBe("1234.5");
    expect(parseDecimalInput("R$ 10,00", 2)).toBe("10.00");
    expect(parseDecimalInput("0.5", 8)).toBe("0.5");
    expect(parseDecimalInput("007", 2)).toBe("7");
  });

  it("recusa texto, negativos e casas demais", () => {
    expect(parseDecimalInput("", 2)).toBeNull();
    expect(parseDecimalInput("abc", 2)).toBeNull();
    expect(parseDecimalInput("-5", 2)).toBeNull();
    expect(parseDecimalInput("1,234", 2)).toBeNull();
  });
});

describe("todayIso", () => {
  it("usa a data local", () => {
    expect(todayIso(new Date(2026, 10, 16, 23, 30))).toBe("2026-11-16");
  });
});

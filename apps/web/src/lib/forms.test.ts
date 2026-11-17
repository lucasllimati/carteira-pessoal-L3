import { describe, expect, it } from "vitest";

import { parseDecimalInput, todayIso } from "./forms";

describe("parseDecimalInput", () => {
  it("aceita o padrão brasileiro", () => {
    expect(parseDecimalInput("1.234,56", 2)).toBe("1234.56");
    expect(parseDecimalInput("1234,5", 2)).toBe("1234.5");
    expect(parseDecimalInput("2.500,00", 2)).toBe("2500.00");
    expect(parseDecimalInput("R$ 10,00", 2)).toBe("10.00");
    expect(parseDecimalInput("007", 2)).toBe("7");
  });

  it("lê ponto único como decimal (frações da Nomad)", () => {
    expect(parseDecimalInput("0.125", 8)).toBe("0.125");
    expect(parseDecimalInput("10.5", 2)).toBe("10.5");
    expect(parseDecimalInput("1234.56", 2)).toBe("1234.56");
  });

  it("lê vários pontos sem vírgula como milhar", () => {
    expect(parseDecimalInput("1.234.567", 2)).toBe("1234567");
  });

  it("recusa o ambíguo em vez de adivinhar", () => {
    // "2.500" pode ser dois mil e quinhentos ou dois e meio: pede a vírgula.
    expect(parseDecimalInput("2.500", 2)).toBeNull();
    expect(parseDecimalInput("12.345", 8)).toBeNull();
  });

  it("recusa texto, negativos e casas demais", () => {
    expect(parseDecimalInput("", 2)).toBeNull();
    expect(parseDecimalInput("abc", 2)).toBeNull();
    expect(parseDecimalInput("-5", 2)).toBeNull();
    expect(parseDecimalInput("1,234", 2)).toBeNull();
    expect(parseDecimalInput("1,2,3", 2)).toBeNull();
  });
});

describe("todayIso", () => {
  it("usa a data local", () => {
    expect(todayIso(new Date(2026, 10, 16, 23, 30))).toBe("2026-11-16");
  });
});

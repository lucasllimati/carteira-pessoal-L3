import { describe, expect, it } from "vitest";

import {
  convertMoney,
  divideMoney,
  fromCents,
  isRate,
  percentOf,
  progressPercent,
  ratio,
  sumMoney,
  toCents,
} from "./decimal";

// Tabelas de entradas das contas em centavos (string decimal da API, nunca `number`).
describe("toCents e fromCents", () => {
  it.each<[string, bigint, string]>([
    ["0", BigInt(0), "0.00"],
    ["-0", BigInt(0), "0.00"],
    ["1.5", BigInt(150), "1.50"],
    ["1.05", BigInt(105), "1.05"],
    ["-0.01", BigInt(-1), "-0.01"],
    [" 12.00 ", BigInt(1200), "12.00"],
    ["90071992547409.93", BigInt("9007199254740993"), "90071992547409.93"],
  ])("%j vira %s centavos e volta como %j", (text, cents, back) => {
    expect(toCents(text)).toBe(cents);
    expect(fromCents(toCents(text))).toBe(back);
  });

  it.each(["", "1.234", "1.", ".5", "+1", "1,00", "1e2", "R$ 1", "--1", "1 000"])(
    "recusa %j",
    (text) => {
      expect(() => toCents(text)).toThrow("Valor monetário inválido");
    },
  );
});

describe("sumMoney", () => {
  it.each<[string[], string]>([
    [[], "0.00"],
    [["0.1", "0.2"], "0.30"],
    [["-0.01", "0.01"], "0.00"],
    [["-1.5", "-0.25"], "-1.75"],
  ])("soma %j em %j", (values, expected) => {
    expect(sumMoney(values)).toBe(expected);
  });
});

describe("convertMoney e isRate", () => {
  it.each<[string, string, string]>([
    ["10.00", "5.4321", "54.32"],
    ["0.01", "0.5", "0.00"], // meio centavo: empate vai para o par (0)
    ["0.03", "0.5", "0.02"], // 1,5 centavo: empate vai para o par (2)
    ["-10.00", "5.5", "-55.00"],
    ["1.00", "1.12345678", "1.12"],
    ["100.00", " 5 ", "500.00"],
  ])("%j × %j = %j", (value, rate, expected) => {
    expect(convertMoney(value, rate)).toBe(expected);
  });

  it.each<[string, boolean]>([
    ["5.4", true],
    [" 5.4 ", true],
    ["5", true],
    ["0.12345678", true],
    ["0.123456789", false],
    ["5,43", false],
    ["-1", false],
    [".5", false],
    ["", false],
  ])("isRate(%j) é %s", (rate, expected) => {
    expect(isRate(rate)).toBe(expected);
    if (!expected) expect(() => convertMoney("1.00", rate)).toThrow("Cotação inválida");
  });
});

describe("ratio, percentOf e divideMoney (meio para o par)", () => {
  it.each<[string, string, number, string | null]>([
    ["1.00", "3.00", 2, "0.33"],
    ["2.00", "3.00", 2, "0.67"],
    ["-1.00", "3.00", 2, "-0.33"],
    ["0.05", "0.10", 0, "0"],
    ["0.15", "0.10", 0, "2"],
    ["1.00", "0", 2, null],
  ])("ratio(%j, %j, %i) = %j", (a, b, places, expected) => {
    expect(ratio(a, b, places)).toBe(expected);
  });

  it.each<[string, string, string | null]>([
    ["1.00", "3.00", "33.3"],
    ["-1.00", "3.00", "-33.3"],
    ["-0.01", "300.00", "0.0"],
    ["5.00", "0.00", null],
  ])("percentOf(%j, %j) = %j", (part, whole, expected) => {
    expect(percentOf(part, whole)).toBe(expected);
  });

  it.each<[string, number, string]>([
    ["10.00", 3, "3.33"],
    ["0.05", 2, "0.02"],
    ["0.15", 2, "0.08"],
    ["-0.15", 2, "-0.08"],
  ])("divideMoney(%j, %i) = %j", (value, count, expected) => {
    expect(divideMoney(value, count)).toBe(expected);
  });
});

describe("progressPercent", () => {
  it.each<[string, string, number]>([
    ["1.00", "3.00", 33.3],
    ["15.00", "10.00", 100],
    ["-5.00", "10.00", 0],
    ["5.00", "0", 0],
    ["5.00", "-10.00", 0],
  ])("progressPercent(%j, %j) = %s", (part, whole, expected) => {
    expect(progressPercent(part, whole)).toBe(expected);
  });
});

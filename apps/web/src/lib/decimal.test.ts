import { describe, expect, it } from "vitest";

import {
  convertMoney,
  divideMoney,
  percentOf,
  percentOfMoney,
  progressPercent,
  ratio,
  sumMoney,
} from "./decimal";

describe("sumMoney", () => {
  it("soma em centavos, sem erro de ponto flutuante", () => {
    expect(sumMoney(["0.10", "0.20"])).toBe("0.30");
    expect(sumMoney(["1234.5", "-10.25", "0"])).toBe("1224.25");
    expect(sumMoney(["-5.00", "2.5"])).toBe("-2.50");
    expect(sumMoney([])).toBe("0.00");
  });

  it("aguenta valores maiores que o inteiro seguro do JavaScript", () => {
    expect(sumMoney(["90071992547409.91", "0.10"])).toBe("90071992547410.01");
  });

  it("recusa texto que não é dinheiro", () => {
    expect(() => sumMoney(["1e3"])).toThrow();
    expect(() => sumMoney(["1.234"])).toThrow();
  });
});

describe("progressPercent", () => {
  it("dá o percentual com uma casa e limita entre 0 e 100", () => {
    expect(progressPercent("10090.00", "24000.00")).toBe(42);
    expect(progressPercent("1.00", "3.00")).toBe(33.3);
    expect(progressPercent("30000.00", "24000.00")).toBe(100);
    expect(progressPercent("-1.00", "24000.00")).toBe(0);
    expect(progressPercent("1.00", "0.00")).toBe(0);
  });
});

describe("ratio", () => {
  it("divides exactly and rounds half to even (money-and-dates rule)", () => {
    expect(ratio("1000.00", "300.00", 1)).toBe("3.3");
    expect(ratio("1000.00", "240.00", 1)).toBe("4.2");
    expect(ratio("50.00", "200.00", 2)).toBe("0.25");
    expect(ratio("-1.00", "8.00", 2)).toBe("-0.12");
    expect(ratio("3.00", "8.00", 2)).toBe("0.38");
  });
  it("is null when dividing by zero", () => {
    expect(ratio("10.00", "0.00", 1)).toBeNull();
  });
});

describe("percentOf", () => {
  it("is the signed percentage with one decimal", () => {
    expect(percentOf("2869.30", "4200.00")).toBe("68.3");
    expect(percentOf("-200.40", "3000.00")).toBe("-6.7");
    expect(percentOf("1.00", "0.00")).toBeNull();
  });

  it("com duas casas, o percentual pequeno não vira zero", () => {
    expect(percentOf("571.00", "1400000.00")).toBe("0.0");
    expect(percentOf("571.00", "1400000.00", 2)).toBe("0.04");
    expect(percentOf("-200.40", "3000.00", 2)).toBe("-6.68");
  });
});

describe("percentOfMoney", () => {
  it("meta em centésimos de % sobre o total, em centavos", () => {
    expect(percentOfMoney("10000.00", 6000)).toBe("6000.00");
    expect(percentOfMoney("100.05", 3333)).toBe("33.35");
  });

  it("empate exato vai para o par, como na API (ROUND_HALF_EVEN)", () => {
    // 5% de 10,50 = 0,525 -> 0,52 (par); 5% de 10,70 = 0,535 -> 0,54 (par).
    expect(percentOfMoney("10.50", 500)).toBe("0.52");
    expect(percentOfMoney("10.70", 500)).toBe("0.54");
  });

  it("zero e valores enormes", () => {
    expect(percentOfMoney("0.00", 5000)).toBe("0.00");
    expect(percentOfMoney("90071992547409.93", 10000)).toBe("90071992547409.93");
  });
});

describe("divideMoney", () => {
  it("splits money by a count, in cents", () => {
    expect(divideMoney("100.00", 3)).toBe("33.33");
    expect(divideMoney("100.00", 6)).toBe("16.67");
    expect(divideMoney("-10.00", 4)).toBe("-2.50");
    // empate: 0,025 vai para o par (0,02) e 0,035 também (0,04)
    expect(divideMoney("0.10", 4)).toBe("0.02");
    expect(divideMoney("0.14", 4)).toBe("0.04");
  });
});

describe("convertMoney", () => {
  it("multiplies by the rate in cents, half even", () => {
    expect(convertMoney("100.00", "5.4321")).toBe("543.21");
    expect(convertMoney("-10.00", "5.4321")).toBe("-54.32");
    expect(convertMoney("0.01", "2.5")).toBe("0.02");
    expect(convertMoney("0.03", "2.5")).toBe("0.08");
  });

  it("refuses a rate that is not a plain decimal", () => {
    expect(() => convertMoney("1.00", "5,43")).toThrow();
    expect(() => convertMoney("1.00", "")).toThrow();
  });
});

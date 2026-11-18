import { describe, expect, it } from "vitest";

import { progressPercent, sumMoney } from "./decimal";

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

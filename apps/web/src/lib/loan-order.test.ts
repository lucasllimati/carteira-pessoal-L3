import { describe, expect, it } from "vitest";

import type { Loan } from "./api";
import { compareOrders, firstInLine, payInOrder } from "./loan-order";

const loan = (patch: Partial<Loan>): Loan =>
  ({
    name: "A",
    method: "price",
    rate_pct: "0",
    rate_period: "month",
    balance: "1000.00",
    next_payment: "100.00",
    ...patch,
  }) as Loan;

describe("qual dívida primeiro", () => {
  it("sem juros, é só dividir", () => {
    expect(payInOrder([loan({})], "0.00", "none")).toMatchObject({ months: 10, interest: "0.00" });
    expect(payInOrder([loan({})], "100.00", "rate")?.months).toBe(5);
  });

  it("os juros de um mês saem do saldo", () => {
    // 1.000 a 1%: 10,00; paga 510: sobram 500, mais 5,00 no segundo mês.
    const one = loan({ rate_pct: "1", next_payment: "510.00" });
    expect(payInOrder([one], "0.00", "none")).toMatchObject({ months: 2, interest: "15.00" });
  });

  it("SAC amortiza sempre o mesmo e a parcela cai", () => {
    const sac = loan({ method: "sac", rate_pct: "1", next_payment: "110.00" });
    // Juros de 10 + 9 + … + 1.
    expect(payInOrder([sac], "0.00", "none")).toMatchObject({ months: 10, interest: "55.00" });
  });

  const dear = loan({ name: "Cara", balance: "5000.00", rate_pct: "8", next_payment: "500.00" });
  const small = loan({ name: "Pequena", balance: "800.00", rate_pct: "1", next_payment: "50.00" });

  it("a de juros mais altos primeiro nunca paga mais juros; a menor acaba uma dívida antes", () => {
    const found = compareOrders([small, dear], "300.00");
    expect(found).not.toBeNull();
    const { none, rate, size } = found!;
    expect(Number(rate.interest)).toBeLessThan(Number(size.interest));
    expect(Number(size.interest)).toBeLessThan(Number(none.interest));
    expect(size.finished[0]).toMatchObject({ name: "Pequena" });
    expect(size.finished[0].month).toBeLessThan(rate.finished[0].month);
    expect(firstInLine([small, dear], "rate")?.name).toBe("Cara");
    expect(firstInLine([small, dear], "size")?.name).toBe("Pequena");
  });

  it("parcela que não vence os juros não tem fim", () => {
    expect(compareOrders([loan({ rate_pct: "20" })], "0.00")).toBeNull();
  });
});

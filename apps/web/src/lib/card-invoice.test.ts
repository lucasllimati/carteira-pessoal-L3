import { describe, expect, it } from "vitest";

import { daysOf, invoiceMonth, mayShift, shiftOf } from "./card-invoice";

const card = { closing_day: 28, due_day: 5 };

describe("em que fatura cai a compra", () => {
  it("antes do fechamento, nesta; do dia dele em diante, na seguinte", () => {
    expect(invoiceMonth("2026-12-27", card)).toBe("2027-01");
    expect(invoiceMonth("2026-12-28", card)).toBe("2027-02");
    expect(invoiceMonth("2026-12-09", { closing_day: 10, due_day: 17 })).toBe("2026-12");
  });

  it("o dia que o mês não tem vira o último", () => {
    const last = { closing_day: 31, due_day: 8 };
    expect(invoiceMonth("2027-02-27", last)).toBe("2027-03");
    expect(invoiceMonth("2027-02-28", last)).toBe("2027-04");
  });

  it("perto do fechamento, diz para que lado pode ter ido", () => {
    expect(mayShift("2026-12-25", card)).toBe("1");
    expect(mayShift("2026-12-30", card)).toBe("-1");
    expect(mayShift("2026-12-15", card)).toBeNull();
  });

  it("lê a escolha pelo mês que a API diz", () => {
    expect(shiftOf("2026-12-27", "2027-01-01", card)).toBe("0");
    expect(shiftOf("2026-12-27", "2027-02-01", card)).toBe("1");
    expect(shiftOf("2026-12-28", "2027-01-01", card)).toBe("-1");
    expect(shiftOf("2026-12-28", null, card)).toBe("0");
  });

  it("sem as duas datas, não há fatura a calcular", () => {
    expect(daysOf({ closing_day: 28, due_day: null })).toBeNull();
  });
});

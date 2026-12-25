import { describe, expect, it } from "vitest";

import type { Holding } from "./api";
import {
  balanceDates,
  entryDeleteQuestion,
  holdingDeleteQuestion,
  netToday,
  staleHoldings,
} from "./holdings";

function holding(changes: Partial<Holding>): Holding {
  return {
    id: "1",
    name: "CDB",
    asset_class: "renda_fixa",
    currency: "BRL",
    institution: null,
    is_emergency_reserve: false,
    imported: false,
    current_value: "1000.00",
    deposits: "1000.00",
    withdrawals: "0.00",
    yield_amount: "0.00",
    yield_pct: "0.00",
    as_of: null,
    closed: false,
    entries: 1,
    incomplete: false,
    maturity_date: null,
    rate_label: null,
    ...changes,
  };
}

describe("staleHoldings", () => {
  it("avisa sem saldo informado e com saldo de mais de 35 dias", () => {
    const today = "2026-11-19";
    const never = holding({ id: "a" });
    const old = holding({ id: "b", as_of: "2026-10-14" }); // 36 dias
    const fresh = holding({ id: "c", as_of: "2026-10-15" }); // 35 dias
    const closed = holding({ id: "d", closed: true });

    expect(staleHoldings([never, old, fresh, closed], today).map((h) => h.id)).toEqual(["a", "b"]);
  });
});

describe("balanceDates", () => {
  it("diz a data, o intervalo e quem entra pelo valor aplicado", () => {
    const day = (as_of: string | null, closed = false) => holding({ as_of, closed });

    expect(balanceDates([day("2026-12-10")])).toBe("Saldo de 10/12/2026");
    expect(balanceDates([day("2026-12-10"), day("2026-10-01"), day(null)])).toBe(
      "Saldos de 01/10/2026 a 10/12/2026; 1 outro pelo valor aplicado",
    );
    expect(balanceDates([day(null)])).toBe("Pelo valor aplicado, sem saldo informado");
    expect(balanceDates([day("2026-12-10", true)])).toBeNull();
  });
});

describe("netToday", () => {
  const projection = (net: string) => ({
    value_today: "1100.00",
    at_maturity: null,
    annual_pct: null,
    net_today: { iof: "0.00", income_tax: "20.00", net },
  });

  it("soma só quem tem taxa e tributação, ao lado do saldo dos mesmos", () => {
    const items = [
      holding({ projection: projection("1080.00") }),
      holding({ current_value: "500.00", projection: projection("510.10") }),
      holding({ current_value: "9999.00" }),
      holding({ closed: true, projection: projection("1.00") }),
    ];

    expect(netToday(items)).toEqual({
      net: "1590.10",
      informed: "1500.00",
      covered: 2,
      total: 3,
    });
    expect(netToday([holding({})])).toBeNull();
  });
});

describe("perguntas antes de excluir", () => {
  it("diz que o que veio do extrato não volta sozinho", () => {
    expect(entryDeleteQuestion(true)).toContain("não traz de volta");
    expect(entryDeleteQuestion(false)).toBe("Excluir este movimento?");
  });

  it("no investimento, avisa dos saldos informados ou que não tem volta", () => {
    expect(holdingDeleteQuestion(holding({ name: "CDB X", imported: true }))).toMatch(
      /^Excluir CDB X e todos os movimentos\? Os saldos que você informou se perdem\..*Trazer de volta/,
    );
    expect(holdingDeleteQuestion(holding({ name: "CDB X", imported: false }))).toBe(
      "Excluir CDB X e todos os movimentos? Isto não pode ser desfeito.",
    );
  });
});

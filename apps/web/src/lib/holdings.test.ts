import { describe, expect, it } from "vitest";

import type { Holding } from "./api";
import { staleHoldings } from "./holdings";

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

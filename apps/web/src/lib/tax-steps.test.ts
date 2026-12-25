import { describe, expect, it } from "vitest";

import type { CostGap, TaxMonth } from "./api";

import { previousMonth, taxSteps } from "./tax-steps";

const month = (over: Partial<TaxMonth>) =>
  ({ month: "2026-11", darf: "0.00", due_date: null, payment: null, ...over }) as TaxMonth;

describe("previousMonth", () => {
  it("goes back over the year", () => {
    expect(previousMonth("2027-01-05")).toBe("2026-12");
    expect(previousMonth("2026-12-25")).toBe("2026-11");
  });
});

describe("taxSteps", () => {
  it("has nothing to pay or check in a month without sales", () => {
    const steps = taxSteps({ months: [], cost_gaps: [], today: "2026-12-25" });

    expect(steps.map((s) => s.done)).toEqual([null, true, null]);
    expect(steps[2]?.hint).toBe("Nenhuma guia a pagar.");
  });

  it("points to the guide that is due and to the missing cost", () => {
    const steps = taxSteps({
      months: [month({ darf: "120.00", due_date: "2026-12-30" })],
      cost_gaps: [{} as CostGap],
      today: "2026-12-25",
    });

    expect(steps.map((s) => s.done)).toEqual([true, false, false]);
    expect(steps[1]?.hint).toBe("1 ativo com custo a informar.");
    expect(steps[2]?.hint).toContain("vence em 30/12/2026");
  });

  it("puts the overdue guide first", () => {
    const steps = taxSteps({
      months: [month({ month: "2026-10", darf: "50.00", due_date: "2026-11-30" })],
      cost_gaps: [],
      today: "2026-12-25",
    });

    expect(steps[2]).toMatchObject({ done: false, hint: "1 guia venceu sem pagamento informado." });
  });
});

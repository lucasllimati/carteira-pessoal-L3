import { describe, expect, it } from "vitest";

import type { BrokerCredit, BrokerCredits } from "./api";
import { checkMonths, checkRows, checkTotals, differenceOf, toRegister } from "./broker-check";

const credit = (id: string, patch: Partial<BrokerCredit>): BrokerCredit => ({
  transaction_id: id,
  account_id: "conta",
  ticker: "HGLG11",
  kind: "rendimento",
  reimbursement: false,
  paid_on: "2026-12-14",
  amount: "110.00",
  quantity: "100",
  status: "registered",
  recorded: "110.00",
  ...patch,
});

const data: BrokerCredits = {
  credits: [
    credit("ok", {}),
    credit("est", { ticker: "ITSA4", status: "estimated", recorded: "30.00", amount: "28.50" }),
    credit("novo", { paid_on: "2026-11-14", status: "missing", recorded: null }),
    credit("outro", { paid_on: "2026-11-10", status: "different", recorded: "100.00" }),
  ],
  absent: [
    {
      ticker: "MXRF11",
      kind: "rendimento",
      reimbursement: false,
      pay_date: "2026-12-15",
      amount: "10.00",
      estimated: true,
    },
  ],
  since: "2026-11-10",
  loose: 0,
};

describe("esperado e o que caiu", () => {
  const rows = checkRows(data);

  it("junta o que caiu e o que faltou, do mais novo para o mais antigo", () => {
    expect(rows.map((r) => [r.ticker, r.status])).toEqual([
      ["MXRF11", "absent"],
      ["HGLG11", "ok"],
      ["ITSA4", "estimated"],
      ["HGLG11", "missing"],
      ["HGLG11", "different"],
    ]);
    expect(checkMonths(rows)).toEqual(["2026-12", "2026-11"]);
  });

  it("só lança o que falta e o estimado", () => {
    expect(toRegister(rows)).toEqual(["est", "novo"]);
  });

  it("a diferença de cada um e a soma fecham", () => {
    expect(rows.map(differenceOf)).toEqual(["-10.00", "0.00", "-1.50", "110.00", "10.00"]);
    expect(checkTotals(rows)).toEqual({
      expected: "250.00",
      fell: "358.50",
      difference: "108.50",
    });
  });
});

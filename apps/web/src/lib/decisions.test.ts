import { describe, expect, it } from "vitest";

import type { PurchaseReason } from "./api";
import { decisionGroups, decisionStats, withoutReason } from "./decisions";

const TODAY = "2026-12-29";
const item = (patch: Partial<PurchaseReason>): PurchaseReason => ({
  id: "a",
  ticker: "ITSA4",
  bought_on: "2026-12-01",
  reason: "Dividendos",
  reread_on: "2027-06-01",
  action: "buy",
  state: "done",
  wait_until: null,
  exit_rule: null,
  verdict: null,
  lesson: null,
  reviewed_on: null,
  ...patch,
});

describe("diário de decisões", () => {
  it("separa o que espera, o que é para rever e o resto", () => {
    const groups = decisionGroups(
      [
        item({ id: "tarde", state: "waiting", wait_until: "2027-01-10" }),
        item({ id: "cedo", state: "waiting", wait_until: "2027-01-02" }),
        item({ id: "rever", reread_on: TODAY }),
        item({ id: "resto" }),
      ],
      TODAY,
    );
    expect(groups.waiting.map((i) => i.id)).toEqual(["cedo", "tarde"]);
    expect(groups.due.map((i) => i.id)).toEqual(["rever"]);
    expect(groups.rest.map((i) => i.id)).toEqual(["resto"]);
  });

  it("conta quem agiu depois da espera, e não quem desistiu ou ainda espera", () => {
    const stats = decisionStats([
      item({ wait_until: "2026-12-01" }),
      item({ wait_until: "2026-12-05" }),
      item({ wait_until: "2026-12-05", state: "dropped" }),
      item({ wait_until: "2027-01-02", state: "waiting" }),
      item({ verdict: "right" }),
      item({ verdict: "wrong" }),
    ]);
    expect(stats).toEqual({ total: 6, reviewed: 2, right: 1, waited: 1, hadWait: 2, dropped: 1 });
  });

  it("venda e desistência não valem como motivo para ter o ativo", () => {
    const written = [
      item({ ticker: "ITSA4" }),
      item({ ticker: "BBAS3", action: "sell" }),
      item({ ticker: "WEGE3", state: "dropped" }),
    ];
    expect(withoutReason(["WEGE3", "ITSA4", "BBAS3", "WEGE3"], written)).toEqual([
      "BBAS3",
      "WEGE3",
    ]);
  });
});

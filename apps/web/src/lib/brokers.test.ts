import { describe, expect, it } from "vitest";

import {
  brokerFilterFrom,
  brokerFilterValue,
  assetBrokers,
  lastBroker,
  matchesBroker,
  sameBroker,
  usedBrokers,
} from "./brokers";

const trade = (institution: string | null, trade_date = "2026-01-10", ticker = "VOO") => ({
  institution,
  ticker,
  trade_date,
  created_at: `${trade_date}T12:00:00Z`,
});

describe("usedBrokers", () => {
  it("da mais usada à menos usada, sem repetir e sem os vazios", () => {
    const trades = [trade("Rico"), trade("XP"), trade(null), trade("XP"), trade("Avenue")];
    expect(usedBrokers(trades)).toEqual(["XP", "Avenue", "Rico"]);
  });
});

describe("sameBroker", () => {
  it("o digitado que já está na lista vira o da lista; o resto fica", () => {
    expect(sameBroker("xp", ["XP", "Itaú"])).toBe("XP");
    expect(sameBroker("ITAU", ["XP", "Itaú"])).toBe("Itaú");
    expect(sameBroker("XP ", ["XP"])).toBe("XP "); // ainda digitando "XP conjunta"
  });
});

describe("assetBrokers", () => {
  it("só os lançamentos do ativo, com os que faltam e as corretoras usadas", () => {
    const own = [trade("XP"), trade(null), trade("Rico"), trade("XP")];
    const trades = [...own, trade("Nomad", "2026-01-10", "MXRF11")].map((t, i) => ({
      ...t,
      id: `t${i}`,
    }));
    expect(assetBrokers(trades, "VOO")).toEqual({
      ids: ["t0", "t1", "t2", "t3"],
      missing: ["t1"],
      names: ["XP", "Rico"],
    });
  });
});

describe("lastBroker", () => {
  it("a do lançamento mais novo do ativo que tem corretora", () => {
    const trades = [
      trade("Avenue", "2024-01-10"),
      trade("Nomad", "2025-01-10"),
      trade(null, "2026-01-10"),
      trade("XP", "2026-02-10", "ITSA4"),
    ];
    expect(lastBroker(trades, " voo ")).toBe("Nomad");
    expect(lastBroker(trades, "PETR4")).toBeNull();
    expect(lastBroker([], "VOO")).toBeNull();
  });
});

describe("filtro por corretora", () => {
  it("vai e volta pelo valor do select, mesmo com um nome igual a uma palavra reservada", () => {
    for (const filter of [
      { kind: "all" } as const,
      { kind: "none" } as const,
      { kind: "one", name: "none" } as const,
    ]) {
      expect(brokerFilterFrom(brokerFilterValue(filter))).toEqual(filter);
    }
  });

  it("todas, sem corretora ou uma", () => {
    expect(matchesBroker(trade(null), { kind: "all" })).toBe(true);
    expect(matchesBroker(trade(null), { kind: "none" })).toBe(true);
    expect(matchesBroker(trade("XP"), { kind: "none" })).toBe(false);
    expect(matchesBroker(trade("XP"), { kind: "one", name: "XP" })).toBe(true);
    expect(matchesBroker(trade("Rico"), { kind: "one", name: "XP" })).toBe(false);
  });
});

import { describe, expect, it } from "vitest";

import type { AccountClosing, Closing } from "./api";
import {
  causeText,
  checkState,
  lowestDay,
  missingToClose,
  monthMoves,
  parseBalance,
} from "./closing";

const day = (day: string, came_in: string, went_out: string, balance: string) => ({
  day,
  came_in,
  went_out,
  balance,
});
const account = (over: Partial<AccountClosing> = {}) =>
  ({
    checked_on: "2026-11-30",
    difference: "0.00",
    days: [
      day("2026-11-01", "100.00", "0.00", "100.00"),
      day("2026-11-02", "0.10", "130.30", "-30.20"),
      day("2026-11-03", "50.00", "0.00", "19.80"),
    ],
    ...over,
  }) as AccountClosing;

describe("fechamento", () => {
  it("diz como está a conferência", () => {
    expect(checkState(account({ checked_on: null, difference: null }), "2026-11-30")).toBe(
      "unchecked",
    );
    expect(checkState(account(), "2026-11-30")).toBe("matches");
    expect(checkState(account(), "2026-12-01")).toBe("stale");
    expect(checkState(account({ difference: "-0.01" }), "2026-12-01")).toBe("differs");
  });

  it("lê saldo negativo e recusa texto", () => {
    expect(parseBalance("0,00")).toBe("0.00");
    expect(parseBalance("-1.234,56")).toBe("-1234.56");
    expect(parseBalance("−10")).toBe("-10");
    expect(parseBalance("-0,00")).toBe("0.00");
    expect(parseBalance("")).toBeNull();
    expect(parseBalance("dez")).toBeNull();
  });

  it("soma o que entrou e saiu e acha o dia mais apertado", () => {
    expect(monthMoves(account())).toEqual({ came: "150.10", went: "130.30", net: "19.80" });
    expect(lowestDay(account())).toEqual({ day: "2026-11-02", balance: "-30.20" });
    expect(lowestDay(account({ days: [] }))).toBeNull();
  });

  it("diz o que falta para fechar", () => {
    const data = {
      as_of: "2026-11-30",
      over: true,
      accounts: [account(), account({ difference: "5.00" }), account({ checked_on: null })],
    } as Closing;
    expect(missingToClose(data)).toEqual([
      "Falta conferir 1 conta.",
      "1 conta não bate com o banco.",
    ]);
    expect(missingToClose({ ...data, accounts: [account()] })).toEqual([]);
    expect(missingToClose({ ...data, over: false, accounts: [account()] })).toHaveLength(1);
  });

  it("mostra os dias sem lançamento", () => {
    const gap = { kind: "gap", start: "2026-11-06", end: "2026-11-19" } as const;
    expect(causeText({ ...gap, explains: false, entries: [] }).title).toBe(
      "Nenhum lançamento de 06/11/2026 a 19/11/2026",
    );
  });
});

import { describe, expect, it } from "vitest";

import {
  ASSUMPTIONS_REVIEW_KEY,
  assumptionsReviewDue,
  readReviewedYear,
  saveReviewedYear,
  yearMonthInSaoPaulo,
} from "./assumptions-review";

function memoryStorage(initial: Record<string, string> = {}): Storage {
  const data = new Map(Object.entries(initial));
  return {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (key) => data.get(key) ?? null,
    key: (index) => [...data.keys()][index] ?? null,
    removeItem: (key) => void data.delete(key),
    setItem: (key, value) => void data.set(key, value),
  };
}

const throwing = {
  getItem: () => {
    throw new Error("blocked");
  },
  setItem: () => {
    throw new Error("blocked");
  },
} as unknown as Storage;

describe("yearMonthInSaoPaulo", () => {
  it("uses the São Paulo calendar, not UTC", () => {
    // 01/01 às 01:00 UTC ainda é 31/12 em São Paulo.
    expect(yearMonthInSaoPaulo(new Date("2027-01-01T01:00:00Z"))).toEqual({
      year: 2026,
      month: 12,
    });
    expect(yearMonthInSaoPaulo(new Date("2027-01-01T03:00:00Z"))).toEqual({
      year: 2027,
      month: 1,
    });
  });
});

describe("assumptionsReviewDue without a saved date", () => {
  it("asks in January when not reviewed this year", () => {
    const now = new Date("2027-01-15T12:00:00Z");
    expect(assumptionsReviewDue({ now, updatedAt: null, reviewedYear: null })).toBe(true);
    expect(assumptionsReviewDue({ now, updatedAt: null, reviewedYear: 2026 })).toBe(true);
  });

  it("stays quiet once reviewed this year", () => {
    const now = new Date("2027-01-15T12:00:00Z");
    expect(assumptionsReviewDue({ now, updatedAt: null, reviewedYear: 2027 })).toBe(false);
  });

  it("stays quiet outside January", () => {
    for (const iso of ["2026-12-07T12:00:00Z", "2027-02-01T12:00:00Z", "2027-07-10T12:00:00Z"]) {
      expect(
        assumptionsReviewDue({ now: new Date(iso), updatedAt: null, reviewedYear: null }),
      ).toBe(false);
    }
  });
});

describe("assumptionsReviewDue with a saved date", () => {
  const now = new Date("2027-06-10T12:00:00Z");

  it("asks when the assumptions are older than 12 months, in any month", () => {
    expect(
      assumptionsReviewDue({ now, updatedAt: "2026-06-09T12:00:00Z", reviewedYear: null }),
    ).toBe(true);
  });

  it("stays quiet at exactly 12 months or less", () => {
    expect(
      assumptionsReviewDue({ now, updatedAt: "2026-06-10T12:00:00Z", reviewedYear: null }),
    ).toBe(false);
    expect(
      assumptionsReviewDue({ now, updatedAt: "2027-01-02T12:00:00Z", reviewedYear: null }),
    ).toBe(false);
  });

  it("recent assumptions win over January", () => {
    expect(
      assumptionsReviewDue({
        now: new Date("2027-01-15T12:00:00Z"),
        updatedAt: "2026-11-01T12:00:00Z",
        reviewedYear: null,
      }),
    ).toBe(false);
  });

  it("dismissed this year stays quiet until the next", () => {
    expect(
      assumptionsReviewDue({ now, updatedAt: "2025-01-01T12:00:00Z", reviewedYear: 2027 }),
    ).toBe(false);
  });

  it("ignores an unreadable date and falls back to January", () => {
    expect(assumptionsReviewDue({ now, updatedAt: "ontem", reviewedYear: null })).toBe(false);
    expect(
      assumptionsReviewDue({
        now: new Date("2027-01-15T12:00:00Z"),
        updatedAt: "ontem",
        reviewedYear: null,
      }),
    ).toBe(true);
  });
});

describe("reviewed year in localStorage", () => {
  it("saves and reads back the year", () => {
    const storage = memoryStorage();
    saveReviewedYear(2027, storage);
    expect(storage.getItem(ASSUMPTIONS_REVIEW_KEY)).toBe("2027");
    expect(readReviewedYear(storage)).toBe(2027);
  });

  it("ignores missing or unknown values", () => {
    expect(readReviewedYear(memoryStorage())).toBeNull();
    expect(readReviewedYear(memoryStorage({ [ASSUMPTIONS_REVIEW_KEY]: "abc" }))).toBeNull();
    expect(readReviewedYear(memoryStorage({ [ASSUMPTIONS_REVIEW_KEY]: "20271" }))).toBeNull();
  });

  it("survives blocked storage", () => {
    expect(readReviewedYear(throwing)).toBeNull();
    expect(() => saveReviewedYear(2027, throwing)).not.toThrow();
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";

import { changedIncome, dailyIncome, forgetDailyIncome } from "./daily-income";

const sync = vi.hoisted(() => vi.fn());
vi.mock("./api", () => ({ syncAutoIncome: sync }));

const nothing = {
  created: 0,
  updated: 0,
  removed: 0,
  already: 3,
  without_position: 0,
  upcoming: 0,
  ignored: 0,
  failed: [],
};

beforeEach(() => {
  forgetDailyIncome();
  sync.mockReset();
  sync.mockResolvedValue(nothing);
});

describe("proventos do dia", () => {
  it("roda uma vez por dia e por pessoa", async () => {
    await dailyIncome("ana@example.com");
    expect(dailyIncome("ana@example.com")).toBeNull();
    await dailyIncome("bia@example.com");
    expect(sync).toHaveBeenCalledTimes(2);
  });

  it("falha ou resposta incompleta: a próxima tela tenta de novo", async () => {
    sync.mockRejectedValueOnce(new Error("fora do ar"));
    await expect(dailyIncome("ana@example.com")).rejects.toThrow();
    sync.mockResolvedValueOnce({ ...nothing, failed: ["ITSA"] });
    await dailyIncome("ana@example.com");
    await dailyIncome("ana@example.com");
    expect(sync).toHaveBeenCalledTimes(3);
  });

  it("só avisa quando algo mudou", () => {
    expect(changedIncome(nothing)).toBe(false);
    expect(changedIncome({ ...nothing, dated: 1 })).toBe(true);
  });
});

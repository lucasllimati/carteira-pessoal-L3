import { beforeEach, describe, expect, it, vi } from "vitest";

import { catchUp, dailyHistory, lastAuto, monthsToCatchUp, setAuto } from "./income-auto-history";

const apply = vi.hoisted(() => vi.fn());
vi.mock("./api", () => ({ applyYahooHistory: apply }));

const done = { created: 1, removed: 0, corrected: 0, dated: 0, failed: [], skipped: [] };
const ANA = "ana@example.com";

beforeEach(() => {
  const kept = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => kept.get(key) ?? null,
    setItem: (key: string, value: string) => void kept.set(key, value),
  });
  apply.mockReset();
  apply.mockResolvedValue(done);
});

describe("busca automática do histórico", () => {
  it("pega o mês passado e este, ou desde o mês anterior ao da última busca", () => {
    expect(monthsToCatchUp(null, "2027-01-01")).toBe(2);
    expect(monthsToCatchUp("2027-01-01", "2027-01-31")).toBe(2);
    expect(monthsToCatchUp("2026-12-31", "2027-01-01")).toBe(3);
    expect(monthsToCatchUp("2026-10-15", "2027-01-01")).toBe(5);
    expect(monthsToCatchUp("1990-01-01", "2027-01-01")).toBe(240);
    expect(monthsToCatchUp("2027-05-01", "2027-01-01")).toBe(2);
  });

  it("só roda se a pessoa ligou, e uma vez por dia", async () => {
    expect(dailyHistory(ANA, "2027-01-01")).toBeNull();
    setAuto(ANA, true);
    expect(dailyHistory("bia@example.com", "2027-01-01")).toBeNull();
    const running = dailyHistory(ANA, "2027-01-01");
    expect(dailyHistory(ANA, "2027-01-01")).toBeNull();
    await running;
    expect(dailyHistory(ANA, "2027-01-01")).toBeNull();
    await dailyHistory(ANA, "2027-01-02");
    expect(apply).toHaveBeenCalledTimes(2);
    expect(apply).toHaveBeenLastCalledWith({ months: 2, add_missing: true, fix: [] });
  });

  it("a que falhou não conta como feita", async () => {
    apply.mockRejectedValueOnce(new Error("fora do ar"));
    await expect(catchUp(ANA, "2027-01-01")).rejects.toThrow();
    expect(lastAuto(ANA)).toBeNull();
    await catchUp(ANA, "2027-01-01");
    expect(lastAuto(ANA)).toBe("2027-01-01");
  });
});

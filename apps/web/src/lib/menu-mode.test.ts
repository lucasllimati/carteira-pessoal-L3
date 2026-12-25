import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { onlySpending, setOnlySpending } from "./menu-mode";
import { startScreen } from "./start-screen";

describe("onlySpending", () => {
  const store = new Map<string, string>();
  beforeEach(() => {
    store.clear();
    vi.stubGlobal("localStorage", {
      getItem: (key: string) => store.get(key) ?? null,
      setItem: (key: string, value: string) => store.set(key, value),
    });
    vi.stubGlobal("window", { dispatchEvent: vi.fn() });
  });
  afterEach(() => vi.unstubAllGlobals());

  it("is off until the person asks, and belongs to one person", () => {
    expect(onlySpending("a@example.com")).toBe(false);

    setOnlySpending("a@example.com", true);

    expect(onlySpending("a@example.com")).toBe(true);
    expect(onlySpending("b@example.com")).toBe(false);
  });

  it("opens the app on Finanças while it is on", () => {
    setOnlySpending("a@example.com", true);
    expect(startScreen("a@example.com")).toBe("/financas");

    setOnlySpending("a@example.com", false);
    expect(startScreen("a@example.com")).toBe("/");
  });
});

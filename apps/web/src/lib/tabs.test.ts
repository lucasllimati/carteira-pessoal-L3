import { describe, expect, it } from "vitest";

import { moveTab } from "@/lib/tabs";

const TABS = ["a", "b", "c"] as const;

describe("moveTab", () => {
  it("anda com as setas em ciclo", () => {
    expect(moveTab(TABS, "a", "ArrowRight")).toBe("b");
    expect(moveTab(TABS, "c", "ArrowRight")).toBe("a");
    expect(moveTab(TABS, "a", "ArrowLeft")).toBe("c");
  });

  it("Home e End vão às pontas", () => {
    expect(moveTab(TABS, "b", "Home")).toBe("a");
    expect(moveTab(TABS, "b", "End")).toBe("c");
  });

  it("outras teclas e valor desconhecido não mexem", () => {
    expect(moveTab(TABS, "a", "Enter")).toBeNull();
    expect(moveTab(TABS, "z" as "a", "ArrowRight")).toBeNull();
  });
});

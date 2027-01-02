import { describe, expect, it } from "vitest";

import { dayTint, squarify } from "./treemap";

describe("squarify", () => {
  const items = [
    { key: "a", value: 6 },
    { key: "b", value: 6 },
    { key: "c", value: 4 },
    { key: "d", value: 3 },
    { key: "e", value: 2 },
    { key: "f", value: 2 },
    { key: "g", value: 1 },
  ];

  it("gives each item an area proportional to its value, inside the box", () => {
    const rects = squarify(items, { x: 0, y: 0, w: 60, h: 40 });

    const total = items.reduce((sum, i) => sum + i.value, 0);
    for (const item of items) {
      const rect = rects.find((r) => r.key === item.key)!;
      expect(rect.w * rect.h).toBeCloseTo((item.value / total) * 60 * 40, 6);
      expect(rect.x).toBeGreaterThanOrEqual(-1e-9);
      expect(rect.y).toBeGreaterThanOrEqual(-1e-9);
      expect(rect.x + rect.w).toBeLessThanOrEqual(60 + 1e-9);
      expect(rect.y + rect.h).toBeLessThanOrEqual(40 + 1e-9);
    }
  });

  it("keeps rectangles close to squares", () => {
    const rects = squarify(items, { x: 0, y: 0, w: 60, h: 40 });

    const worst = Math.max(...rects.map((r) => Math.max(r.w / r.h, r.h / r.w)));
    expect(worst).toBeLessThan(3);
  });

  it("drops items without value and handles a single item", () => {
    expect(squarify([{ key: "x", value: 0 }], { x: 0, y: 0, w: 10, h: 10 })).toEqual([]);
    expect(squarify([{ key: "x", value: 5 }], { x: 2, y: 3, w: 10, h: 4 })).toEqual([
      { key: "x", x: 2, y: 3, w: 10, h: 4 },
    ]);
  });
});

describe("squarify layout", () => {
  it("covers the box without overlaps", () => {
    const items = [9, 7, 5, 4, 3, 2, 1, 1, 0.5].map((value, i) => ({ key: `k${i}`, value }));

    const rects = squarify(items, { x: 0, y: 0, w: 100, h: 55 });

    const area = rects.reduce((sum, r) => sum + r.w * r.h, 0);
    expect(area).toBeCloseTo(100 * 55, 6);
    for (const a of rects) {
      for (const b of rects) {
        if (a === b) continue;
        const overlapW = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
        const overlapH = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
        expect(overlapW <= 1e-9 || overlapH <= 1e-9).toBe(true);
      }
    }
  });
});

describe("dayTint", () => {
  it("escreve o sinal e reforça a cor até 3%", () => {
    expect(dayTint("1.5")).toMatchObject({ color: expect.stringContaining("--gain) 31%") });
    expect(dayTint("-3").color).toContain("--loss) 50%");
    expect(dayTint("-40").color).toBe(dayTint("-3").color);
    expect(dayTint("-3").text).toMatch(/^[-−]3/);
  });

  it("fica neutro parado ou sem cotação", () => {
    expect(dayTint("0").color).toBe("var(--mist)");
    expect(dayTint(null)).toEqual({ text: "sem cotação", color: "var(--mist)" });
  });
});

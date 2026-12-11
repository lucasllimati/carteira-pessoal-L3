import { describe, expect, it } from "vitest";

import { hintPosition } from "./term-hint";

describe("hintPosition", () => {
  it("opens right below the question mark when it fits", () => {
    expect(hintPosition({ left: 40, bottom: 100 }, 1366)).toEqual({
      left: 40,
      top: 104,
      width: 256,
    });
  });

  it("moves left instead of leaving the screen on the right edge", () => {
    expect(hintPosition({ left: 360, bottom: 10 }, 390).left).toBe(390 - 256 - 8);
  });

  it("shrinks on very narrow screens and keeps the margin", () => {
    expect(hintPosition({ left: 0, bottom: 0 }, 200)).toEqual({ left: 8, top: 4, width: 184 });
  });
});

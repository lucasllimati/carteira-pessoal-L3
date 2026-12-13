import { describe, expect, it } from "vitest";

import { portfolioFirstSteps } from "./portfolio-steps";

describe("portfolioFirstSteps", () => {
  it("lista os quatro passos na ordem e marca o que já foi feito", () => {
    const steps = portfolioFirstSteps({ checked: false, goals: false, quotes: true });
    expect(steps.map((s) => [s.id, s.done])).toEqual([
      ["import", true],
      ["check", false],
      ["goals", false],
      ["quotes", true],
    ]);
  });

  it("tudo feito", () => {
    const steps = portfolioFirstSteps({ checked: true, goals: true, quotes: true });
    expect(steps.every((s) => s.done)).toBe(true);
  });
});

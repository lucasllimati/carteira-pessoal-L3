import { describe, expect, it } from "vitest";

import { checkText } from "./invoice-check";

const check = (difference: string) => ({ bank_total: "100.00", difference, hints: [] });

describe("fatura conferida com o banco", () => {
  it("diz quando bate, quando falta e quando sobra", () => {
    expect(checkText(check("0.00"), "BRL", false)).toEqual({
      ok: true,
      text: "Bate com o banco.",
    });
    expect(checkText(check("30.00"), "BRL", false).text).toMatch(/^Faltam R\$\s30,00 no app/);
    expect(checkText(check("-30.00"), "BRL", false).text).toMatch(/soma R\$\s30,00 a mais/);
  });

  it("com valores ocultos não mostra a diferença", () => {
    expect(checkText(check("30.00"), "BRL", true).text).not.toContain("30");
  });
});

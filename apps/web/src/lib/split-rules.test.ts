import { describe, expect, it } from "vitest";

import { ruleText } from "./split-rules";

const accounts = [{ id: "c", name: "Cartão azul" }];
const rule = { id: "1", who: "Bia", pattern: null, account_id: "c", own_pct: "0.00" };

describe("divisão de sempre em palavras", () => {
  it("diz a loja, o cartão e a parte da pessoa", () => {
    expect(ruleText(rule, accounts)).toBe("todas as compras em Cartão azul: nada é seu");
    expect(ruleText({ ...rule, pattern: "FEIRA", account_id: null, own_pct: "50.00" }, [])).toBe(
      '"FEIRA": 50% é seu',
    );
    expect(ruleText({ ...rule, own_pct: "33.50" }, accounts)).toMatch(/: 33,5% é seu$/);
  });
});

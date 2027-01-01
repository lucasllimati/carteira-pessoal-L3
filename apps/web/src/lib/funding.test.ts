import { describe, expect, it } from "vitest";

import type { FinanceTransaction, FundingFlow } from "./api";
import { mainSources, moveInOrder, sourceUses } from "./funding";

const entry = (id: string, description: string) =>
  ({ id, description, title: null, posted_on: "2026-12-05" }) as FinanceTransaction;
const flow = (changes: Partial<FundingFlow>): FundingFlow => ({
  source: "income",
  source_id: "s",
  source_category_id: null,
  target: "expense",
  target_id: "m",
  target_category_id: null,
  amount: "10.00",
  chosen: false,
  ...changes,
});

describe("o que cada entrada pagou", () => {
  it("soma por entrada: gastos, guardado e o que ficou", () => {
    const uses = sourceUses({
      transactions: [entry("s", "Salário"), entry("m", "Mercado"), entry("c", "Aplicação")],
      flows: [
        flow({ source: "before", source_id: null, amount: "3.00" }),
        flow({ chosen: true }),
        flow({ target: "stored", target_id: "c", amount: "5.50" }),
        flow({ target: "left", target_id: null, amount: "1.00" }),
      ],
    });
    expect(uses.map((u) => [u.name, u.total, u.spent, u.stored, u.left])).toEqual([
      ["Salário", "16.50", "10.00", "5.50", "1.00"],
      ["O que você já tinha", "3.00", "3.00", "0.00", "0.00"],
    ]);
    expect(uses[0].paid).toEqual([{ key: "m-0", name: "Mercado", amount: "10.00", chosen: true }]);
  });

  it("diz quando o dinheiro é de um mês e o gasto é do outro", () => {
    const uses = sourceUses({
      transactions: [entry("s", "Salário"), entry("m", "Mercado"), entry("n", "Bônus")],
      flows: [flow({ source: "before" }), flow({ source_id: "n", target: "left", target_id: "m" })],
    });
    expect(uses.map((u) => u.name)).toEqual(["Bônus", "Salário, do mês anterior"]);
    expect(uses[0].paid[0].name).toBe("Mercado, do mês seguinte");
  });
});

describe("a ordem das rendas", () => {
  it("troca só com a vizinha que aparece", () => {
    expect(moveInOrder(["a", "x", "b"], ["a", "b"], "b", -1)).toEqual(["b", "x", "a"]);
    expect(moveInOrder(["a", "b"], ["a", "b"], "a", -1)).toEqual(["a", "b"]);
    expect(moveInOrder(["a", "b"], ["a", "b"], "z", 1)).toEqual(["a", "b"]);
  });
});

describe("a lista curta de quem pagou", () => {
  const priced = (id: string, amount: string) => ({ ...entry(id, id), amount });
  const others = ["5.00", "900.00", "10.00", "80.00", "1000.00", "7.00"].map((amount, i) =>
    priced(`o${i}`, amount),
  );
  const yields = ["3000.00", "0.10", "0.20"].map((amount, i) => priced(`y${i}`, amount));
  const ids = (list: FinanceTransaction[]) => list.map(({ id }) => id);

  it("fica com as três maiores de cada tipo, na mesma ordem, sem os rendimentos", () => {
    const groups = [
      { kind: "other" as const, ids: ids(others) },
      { kind: "yield" as const, ids: ids(yields) },
    ];
    const options = [...others, ...yields];
    expect(mainSources(options, groups, new Set())).toEqual([
      { kind: "other", ids: ["o1", "o3", "o4"] },
    ]);
    expect(mainSources(options, groups, new Set(["o0", "y1", null]))).toEqual([
      { kind: "other", ids: ["o0", "o1", "o3", "o4"] },
      { kind: "yield", ids: ["y1"] },
    ]);
  });

  it("não corta a lista que já é curta nem esconde quem só tem rendimentos", () => {
    const few = [{ kind: "yield" as const, ids: ids(yields) }];
    expect(mainSources(yields, few, new Set())).toBe(few);
    const many = Array.from({ length: 9 }, (_, i) => priced(`r${i}`, `${i + 1}.00`));
    const only = [{ kind: "yield" as const, ids: ids(many) }];
    expect(mainSources(many, only, new Set())).toEqual([
      { kind: "yield", ids: ["r6", "r7", "r8"] },
    ]);
  });
});

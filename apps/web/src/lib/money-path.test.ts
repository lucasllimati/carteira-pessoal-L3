import { describe, expect, it } from "vitest";

import { toCents } from "./decimal";
import type { CategoryBar } from "./finance";
import { moneyPath, pathLayout } from "./money-path";

const bar = (key: string, total: string): CategoryBar => ({
  key,
  label: key,
  total,
  count: 1,
  width: 0,
});
const names = (nodes: { label: string; total: string }[]) => nodes.map((n) => [n.label, n.total]);

describe("caminho do dinheiro", () => {
  it("o que sobrou fecha a conta", () => {
    const path = moneyPath([bar("Salário", "1000.00")], [bar("Lazer", "300.10")]);
    expect(names(path?.to ?? [])).toEqual([
      ["Lazer", "300.10"],
      ["Sobrou", "699.90"],
    ]);
  });

  it("gastou mais do que entrou: a diferença é do que já tinha", () => {
    const path = moneyPath([bar("Salário", "100.00")], [bar("Lazer", "150.00")]);
    expect(names(path?.from ?? [])).toEqual([
      ["Salário", "100.00"],
      ["Do que você já tinha", "50.00"],
    ]);
    expect(path?.total).toBe("150.00");
  });

  it("a caixinha entra dos dois lados, e o resto é o que ficou na conta", () => {
    const path = moneyPath(
      [bar("Salário", "1000.00")],
      [bar("Lazer", "300.00")],
      [
        { key: "g", label: "Guardado na caixinha", stored: "500.00", taken: "0.00" },
        { key: "r", label: "Retirado da caixinha", stored: "0.00", taken: "50.00" },
      ],
    );
    expect(names(path?.from ?? [])).toEqual([
      ["Salário", "1000.00"],
      ["Retirado da caixinha", "50.00"],
    ]);
    expect(names(path?.to ?? [])).toEqual([
      ["Lazer", "300.00"],
      ["Guardado na caixinha", "500.00"],
      ["Ficou na conta", "250.00"],
    ]);
  });

  it("junta os pequenos, ignora estorno maior que o gasto e precisa dos dois lados", () => {
    const many = Array.from({ length: 10 }, (_, i) => bar(`c${i}`, `${10 - i}.00`));
    const path = moneyPath([bar("Salário", "55.00")], [...many, bar("estorno", "-9.00")]);
    expect(path?.to).toHaveLength(7);
    expect(names(path?.to ?? []).at(-1)).toEqual(["Outras 4", "10.00"]);
    expect(path?.to.at(-1)?.category).toBeUndefined();
    expect(moneyPath([], [bar("Lazer", "1.00")])).toBeNull();
    expect(moneyPath([bar("Salário", "1.00")], [])).toBeNull();
  });

  it("os textos nunca se encostam e as faixas seguem o valor", () => {
    const path = moneyPath(
      [bar("Salário", "10000.00")],
      [bar("a", "9000.00"), bar("b", "1.00"), bar("c", "1.00")],
    );
    if (!path) throw new Error("sem caminho");
    const { height, to } = pathLayout(path);
    for (let i = 1; i < to.length; i += 1)
      expect(to[i].center - to[i - 1].center).toBeGreaterThanOrEqual(40);
    expect(to[0].size / to[3].size).toBeCloseTo(
      Number(toCents(path.to[0].total)) / Number(toCents(path.to[3].total)),
    );
    expect(height).toBeGreaterThanOrEqual((to.at(-1)?.center ?? 0) + 20);
  });
});

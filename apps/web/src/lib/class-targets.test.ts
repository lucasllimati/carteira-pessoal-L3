import { describe, expect, it } from "vitest";

import type { ClassSlice, CustomClass } from "./api";
import { savedTargets, splitTargets } from "./class-targets";

const GOLD: CustomClass = { id: "c1", name: "Ouro", currency: "BRL", base_class: "etfs" };

function slice(extra: Partial<ClassSlice>): ClassSlice {
  return {
    currency: "BRL",
    asset_class: "etfs",
    current_value: "0.00",
    total_cost: "0.00",
    weight_pct: "0.00",
    target_pct: null,
    target_gap: null,
    positions: 0,
    ...extra,
  };
}

describe("savedTargets", () => {
  it("separa a meta da criada da meta da base e ignora a outra moeda", () => {
    const saved = savedTargets(
      "BRL",
      [
        slice({ target_pct: "40.00" }),
        slice({ target_pct: "12.50", custom_class: { id: "c1", name: "Ouro" } }),
        slice({ currency: "USD", asset_class: "outros", target_pct: "90.00" }),
      ],
      [GOLD],
    );
    expect(saved).toMatchObject({ etfs: "40", c1: "12,50", outros: "" });
  });
});

describe("splitTargets", () => {
  it("manda as fixas e as criadas separadas, sem vazios", () => {
    expect(splitTargets({ etfs: "60", c1: "40", acoes: "" }, [GOLD])).toEqual({
      targets: { etfs: "60.00" },
      custom: { c1: "40.00" },
    });
  });

  it("sem nada preenchido, os dois vão vazios", () => {
    expect(splitTargets({ etfs: "", c1: "" }, [GOLD])).toEqual({ targets: {}, custom: {} });
  });
});

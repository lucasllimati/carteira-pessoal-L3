import { describe, expect, it } from "vitest";

import type { ClassSlice } from "./api";
import { parseLimit } from "./concentration";
import { matchingProfile, RISK_PROFILES, targetsAboveLimit } from "./risk-profile";

const slice = (asset_class: string, target: string | null, currency = "BRL") =>
  ({ asset_class, target_pct: target, currency }) as ClassSlice;

describe("RISK_PROFILES", () => {
  it("sugere só limites que a API aceita, do menor para o maior por ativo", () => {
    expect(RISK_PROFILES.map((p) => [p.key, p.limits.asset, p.limits.class])).toEqual([
      ["conservador", "5", "70"],
      ["moderado", "10", "50"],
      ["arrojado", "20", "60"],
    ]);
    for (const { limits } of RISK_PROFILES) {
      expect(parseLimit(limits.asset)).toBe(limits.asset);
      expect(parseLimit(limits.class)).toBe(limits.class);
    }
  });
});

describe("matchingProfile", () => {
  it("reconhece o perfil pelos dois limites, sem depender das casas decimais", () => {
    expect(matchingProfile({ asset: "10.00", class: "50" })).toBe("moderado");
  });

  it("com um limite diferente ou vazio, não é perfil nenhum", () => {
    expect(matchingProfile({ asset: "10", class: "55" })).toBeNull();
    expect(matchingProfile({ asset: "10", class: null })).toBeNull();
    expect(matchingProfile({ asset: null, class: null })).toBeNull();
  });
});

describe("targetsAboveLimit", () => {
  const classes = [
    slice("acoes", "60"),
    slice("fiis", "50"),
    slice("etfs", null),
    slice("stocks", "90", "USD"),
  ];

  it("aponta a meta maior que o limite, só na moeda da tela", () => {
    expect(targetsAboveLimit(classes, "BRL", "50")).toEqual([
      { key: "acoes", name: "Ações", target: "60" },
    ]);
  });

  it("sem limite por classe não aponta nada", () => {
    expect(targetsAboveLimit(classes, "BRL", null)).toEqual([]);
  });
});

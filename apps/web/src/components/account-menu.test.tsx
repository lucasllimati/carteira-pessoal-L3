import { describe, expect, it } from "vitest";

import { accountItems } from "./account-menu";
import { DESTINATIONS, GROUPS } from "./nav-items";

describe("menu da conta", () => {
  it("traz o que saiu da barra lateral; a administração só para quem administra", () => {
    const labels = (admin: boolean) => accountItems(admin).map((item) => item.label);
    expect(labels(false)).toEqual([
      "Carteiras e família",
      "Glossário",
      "Lixeira",
      "Conta e privacidade",
    ]);
    expect(labels(true)).toContain("Administração");
  });

  it("nada se repete na barra lateral, e o Ir para… continua achando tudo", () => {
    const side = new Set(GROUPS.flatMap((group) => group.items).map((item) => item.href));
    for (const item of accountItems(false)) {
      expect(side.has(item.href)).toBe(false);
      expect(DESTINATIONS.some((d) => d.href === item.href)).toBe(true);
    }
  });
});

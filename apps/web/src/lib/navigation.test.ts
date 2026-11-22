import { describe, expect, it } from "vitest";

import { isActive } from "./navigation";

describe("isActive", () => {
  it("a visão geral só vale na raiz", () => {
    expect(isActive("/", "/")).toBe(true);
    expect(isActive("/carteira", "/")).toBe(false);
  });

  it("vale para a rota e as filhas dela", () => {
    expect(isActive("/carteira", "/carteira")).toBe(true);
    expect(isActive("/carteira/ITSA4", "/carteira")).toBe(true);
  });

  it("não confunde rotas com o mesmo começo (/carteiras não é /carteira)", () => {
    expect(isActive("/carteiras", "/carteira")).toBe(false);
    expect(isActive("/carteira", "/carteiras")).toBe(false);
  });
});

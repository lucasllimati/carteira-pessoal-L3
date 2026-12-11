import { describe, expect, it } from "vitest";

import { currentDestination, isActive, isEntryActive, sectionTabs } from "./navigation";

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

describe("isEntryActive", () => {
  const positions = { href: "/carteira", also: ["/metas"] };

  it("acende na própria rota, nas filhas e no detalhe", () => {
    expect(isEntryActive("/carteira", positions)).toBe(true);
    expect(isEntryActive("/metas", positions)).toBe(true);
    expect(isEntryActive("/carteira/ITSA4", positions)).toBe(true);
  });

  it("não acende em rota parecida nem sem filhas", () => {
    expect(isEntryActive("/carteiras", positions)).toBe(false);
    expect(isEntryActive("/metas", { href: "/analise" })).toBe(false);
  });
});

describe("currentDestination", () => {
  const all = [
    { href: "/", label: "Visão geral" },
    { href: "/carteira", label: "Posições" },
    { href: "/carteira/novo", label: "Nova posição" },
    { href: "/metas", label: "Metas por ativo" },
  ];

  it("acha a tela filha pelo nome dela, não pelo item do menu", () => {
    expect(currentDestination("/metas", all)?.label).toBe("Metas por ativo");
  });

  it("prefere o endereço mais específico", () => {
    expect(currentDestination("/carteira/novo", all)?.label).toBe("Nova posição");
    expect(currentDestination("/carteira/ITSA4", all)?.label).toBe("Posições");
  });

  it("tela desconhecida não acha nada", () => {
    expect(currentDestination("/nao-existe", all)).toBeUndefined();
  });
});

describe("sectionTabs", () => {
  const sections = [
    [
      { href: "/carteira", label: "Ativos" },
      { href: "/metas", label: "Metas por ativo" },
    ],
    [
      { href: "/proventos", label: "Proventos" },
      { href: "/aluguel", label: "Aluguel de ações" },
    ],
  ];

  it("mostra as abas na tela-mãe e na filha", () => {
    expect(sectionTabs("/carteira", sections)?.map((tab) => tab.href)).toEqual([
      "/carteira",
      "/metas",
    ]);
    expect(sectionTabs("/aluguel", sections)?.[0].href).toBe("/proventos");
  });

  it("não mostra abas no detalhe de um ativo nem em tela sem seção", () => {
    expect(sectionTabs("/carteira/ITSA4", sections)).toBeUndefined();
    expect(sectionTabs("/analise", sections)).toBeUndefined();
  });
});

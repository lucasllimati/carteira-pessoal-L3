import { describe, expect, it } from "vitest";

import { ADVANCED, DESTINATIONS, GROUPS, POSITIONS, SECTIONS } from "@/components/nav-items";

import {
  currentDestination,
  essentialTabs,
  isActive,
  isEntryActive,
  sectionTabs,
} from "./navigation";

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
    expect(sectionTabs("/conta", sections)).toBeUndefined();
  });
});

describe("abas do menu de verdade", () => {
  it("a Análise tem oito abas, iguais em todas elas", () => {
    const tabs = [
      "/analise",
      "/analise/oportunidades",
      "/analise/acoes",
      "/analise/fiis",
      "/analise/grafico",
      "/analise/comparar",
      "/analise/risco",
      "/analise/simulador",
    ];
    for (const href of tabs) {
      expect(sectionTabs(href, SECTIONS)?.map((tab) => tab.href)).toEqual(tabs);
    }
    expect(currentDestination("/analise/risco", DESTINATIONS)?.label).toBe("Risco");
  });

  it("o cadastro dos ativos é uma aba de Posições e acende Posições", () => {
    expect(sectionTabs("/cadastro", SECTIONS)?.[0].href).toBe("/carteira");
    expect(isEntryActive("/cadastro", POSITIONS)).toBe(true);
  });

  it("Importar tem item próprio no menu e só ele acende", () => {
    const items = GROUPS.flatMap((group) => group.items);
    expect(items.filter((i) => isEntryActive("/importar", i)).map((i) => i.label)).toEqual([
      "Importar",
    ]);
  });

  it("Resumos é o nome no menu; a tela segue com o título dela", () => {
    const items = GROUPS.flatMap((group) => group.items);
    expect(items.find((i) => isEntryActive("/resumo", i))?.label).toBe("Resumos");
    expect(currentDestination("/fechamento", DESTINATIONS)?.label).toBe("Fechamento do mês");
    expect(currentDestination("/glossario", DESTINATIONS)?.label).toBe("Glossário");
  });

  it("o resumo da semana e o relatório anual são abas do Fechamento do mês", () => {
    expect(sectionTabs("/relatorio-anual", SECTIONS)?.map((tab) => tab.href)).toEqual([
      "/fechamento",
      "/resumo",
      "/revisao",
      "/relatorio-anual",
    ]);
    expect(currentDestination("/relatorio-anual", DESTINATIONS)?.label).toBe("Relatório anual");
  });
});

describe("modo Essencial", () => {
  it("tira as abas de análise fina, menos a que está aberta", () => {
    const tabs = sectionTabs("/analise", SECTIONS)!;
    const kept = (path: string) => essentialTabs(tabs, path, ADVANCED).map((tab) => tab.href);
    expect(kept("/analise")).toEqual(["/analise", "/analise/oportunidades", "/analise/risco"]);
    expect(kept("/analise/fiis")).toContain("/analise/fiis");
  });

  it("nunca esconde a tela de um item do menu", () => {
    const menu = GROUPS.flatMap((group) => group.items).map((item) => item.href);
    expect(menu.filter((href) => ADVANCED.has(href))).toEqual([]);
  });
});

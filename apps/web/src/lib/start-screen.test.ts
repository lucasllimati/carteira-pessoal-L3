import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  forgetOpened,
  markOpened,
  openingTarget,
  ownerTag,
  saveStartScreen,
  startScreen,
} from "./start-screen";

const ANA = "ana@exemplo.com";
const BIA = "bia@exemplo.com";

function memoryStorage() {
  const items = new Map<string, string>();
  return {
    getItem: (key: string) => items.get(key) ?? null,
    setItem: (key: string, value: string) => void items.set(key, value),
    removeItem: (key: string) => void items.delete(key),
    keys: () => [...items.keys()],
  };
}

describe("tela inicial", () => {
  let local: ReturnType<typeof memoryStorage>;

  beforeEach(() => {
    local = memoryStorage();
    vi.stubGlobal("localStorage", local);
    vi.stubGlobal("sessionStorage", memoryStorage());
  });

  it("sem escolha, abre na Visão geral", () => {
    expect(startScreen(ANA)).toBe("/");
    expect(openingTarget(ANA, "/")).toBeNull();
  });

  it("leva à tela escolhida só na abertura", () => {
    saveStartScreen(ANA, "/financas");
    expect(openingTarget(ANA, "/")).toBe("/financas");
    markOpened();
    // Depois de aberto, "Visão geral" no menu tem de abrir a Visão geral.
    expect(openingTarget(ANA, "/")).toBeNull();
  });

  it("sair e entrar de novo conta como abertura", () => {
    saveStartScreen(ANA, "/patrimonio");
    markOpened();
    forgetOpened();
    expect(openingTarget(ANA, "/")).toBe("/patrimonio");
  });

  it("um link direto para outra tela é respeitado", () => {
    saveStartScreen(ANA, "/financas");
    expect(openingTarget(ANA, "/proventos")).toBeNull();
  });

  it("a escolha é de cada pessoa, e o e-mail não fica guardado", () => {
    saveStartScreen(ANA, "/financas");
    expect(startScreen(BIA)).toBe("/");
    expect(local.keys().join()).not.toContain("ana");
    expect(ownerTag("ANA@exemplo.com")).toBe(ownerTag(ANA));
  });

  it("valor desconhecido no navegador não vira endereço", () => {
    local.setItem(`carteira:start-screen:${ownerTag(ANA)}`, "https://exemplo.com");
    expect(startScreen(ANA)).toBe("/");
  });

  it("com o armazenamento bloqueado, abre na Visão geral", () => {
    const blocked = () => {
      throw new Error("bloqueado");
    };
    const storage = { getItem: blocked, setItem: blocked, removeItem: blocked };
    vi.stubGlobal("localStorage", storage);
    vi.stubGlobal("sessionStorage", storage);
    saveStartScreen(ANA, "/financas");
    markOpened();
    forgetOpened();
    expect(openingTarget(ANA, "/")).toBeNull();
  });
});

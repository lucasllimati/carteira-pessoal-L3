import { afterEach, describe, expect, it, vi } from "vitest";

import {
  applyTheme,
  currentTheme,
  nextTheme,
  readTheme,
  resetThemeForTests,
  saveTheme,
  setTheme,
  subscribeTheme,
  THEME_BOOT_SCRIPT,
  THEME_KEY,
  THEMES,
  type ThemeRoot,
} from "./theme";

function memoryStorage(initial: Record<string, string> = {}): Storage {
  const data = new Map(Object.entries(initial));
  return {
    get length() {
      return data.size;
    },
    clear: () => data.clear(),
    getItem: (key) => data.get(key) ?? null,
    key: (index) => [...data.keys()][index] ?? null,
    removeItem: (key) => void data.delete(key),
    setItem: (key, value) => void data.set(key, value),
  };
}

const blocked = {
  getItem: () => {
    throw new Error("bloqueado");
  },
  setItem: () => {
    throw new Error("bloqueado");
  },
  removeItem: () => {
    throw new Error("bloqueado");
  },
} as unknown as Storage;

function fakeRoot(): ThemeRoot & { attrs: Map<string, string> } {
  const attrs = new Map<string, string>();
  return {
    attrs,
    setAttribute: (name, value) => void attrs.set(name, value),
    removeAttribute: (name) => void attrs.delete(name),
  };
}

/** `window`, `document` e `localStorage` falsos para `setTheme` e o script do `<head>`. */
function fakeBrowser(storage: Storage | "throws") {
  const root = fakeRoot();
  const listeners = new Map<string, ((event: unknown) => void)[]>();
  const win = {
    addEventListener: (type: string, fn: (event: unknown) => void) =>
      listeners.set(type, [...(listeners.get(type) ?? []), fn]),
    removeEventListener: () => undefined,
    dispatchEvent: () => true,
  };
  vi.stubGlobal("window", win);
  vi.stubGlobal("document", { documentElement: root });
  if (storage === "throws") {
    Object.defineProperty(globalThis, "localStorage", {
      configurable: true,
      get() {
        throw new DOMException("bloqueado", "SecurityError");
      },
    });
  } else {
    vi.stubGlobal("localStorage", storage);
  }
  return {
    root,
    fire: (type: string, event: unknown) => listeners.get(type)?.forEach((fn) => fn(event)),
  };
}

afterEach(() => {
  vi.unstubAllGlobals();
  Reflect.deleteProperty(globalThis, "localStorage");
  resetThemeForTests();
});

describe("tema", () => {
  it("lista os cinco temas com o automático primeiro", () => {
    expect(THEMES.map((theme) => theme.id)).toEqual([
      "auto",
      "mata-claro",
      "mata-escuro",
      "branco",
      "preto",
    ]);
  });

  it("lembra a escolha e ignora valor desconhecido", () => {
    const storage = memoryStorage();
    saveTheme("preto", storage);
    expect(readTheme(storage)).toBe("preto");
    expect(readTheme(memoryStorage({ [THEME_KEY]: "rosa" }))).toBe("auto");
    expect(readTheme(memoryStorage())).toBe("auto");
  });

  it("armazenamento bloqueado vale o automático, sem erro", () => {
    expect(readTheme(blocked)).toBe("auto");
    expect(() => saveTheme("branco", blocked)).not.toThrow();
  });

  it("navegador que lança ao ler o localStorage não quebra", () => {
    fakeBrowser("throws");
    expect(readTheme()).toBe("auto");
    expect(() => saveTheme("preto")).not.toThrow();
  });

  it("aplica o tema no html e o automático tira o atributo", () => {
    const root = fakeRoot();
    applyTheme("preto", root);
    expect(root.attrs.get("data-theme")).toBe("preto");
    applyTheme("auto", root);
    expect(root.attrs.has("data-theme")).toBe(false);
  });

  it("o atalho percorre os temas em ordem e volta ao começo", () => {
    expect(nextTheme("auto")).toBe("mata-claro");
    expect(nextTheme("preto")).toBe("auto");
  });

  it("o tema atual fica certo mesmo sem armazenamento e avisa quem acompanha", () => {
    const { root } = fakeBrowser(blocked);
    const seen: string[] = [];
    const stop = subscribeTheme(() => seen.push(currentTheme()));

    setTheme("preto");

    expect(currentTheme()).toBe("preto");
    expect(root.attrs.get("data-theme")).toBe("preto");
    expect(seen).toEqual(["preto"]);
    stop();
  });

  it("a escolha feita em outra aba chega a quem acompanha", () => {
    const storage = memoryStorage();
    const { root, fire } = fakeBrowser(storage);
    const seen: string[] = [];
    subscribeTheme(() => seen.push(currentTheme()));

    storage.setItem(THEME_KEY, "branco");
    fire("storage", { key: THEME_KEY });

    expect(currentTheme()).toBe("branco");
    expect(root.attrs.get("data-theme")).toBe("branco");
    expect(seen).toEqual(["branco"]);
  });

  it("o script de antes da pintura aplica o tema salvo e não quebra sem armazenamento", () => {
    const run = (storage: Storage) => {
      const root = fakeRoot();
      const win = { addEventListener: () => undefined };
      new Function("localStorage", "document", "window", THEME_BOOT_SCRIPT)(
        storage,
        { documentElement: root },
        win,
      );
      return root;
    };
    expect(run(memoryStorage({ [THEME_KEY]: "mata-escuro" })).attrs.get("data-theme")).toBe(
      "mata-escuro",
    );
    expect(run(memoryStorage({ [THEME_KEY]: "<script>" })).attrs.has("data-theme")).toBe(false);
    expect(run(blocked).attrs.has("data-theme")).toBe(false);
  });

  it("o script do head acompanha a troca feita em outra aba, em qualquer tela", () => {
    const storage = memoryStorage();
    const root = fakeRoot();
    let onStorage: (event: { key: string }) => void = () => undefined;
    const win = { addEventListener: (_: string, fn: typeof onStorage) => (onStorage = fn) };
    new Function("localStorage", "document", "window", THEME_BOOT_SCRIPT)(
      storage,
      { documentElement: root },
      win,
    );

    storage.setItem(THEME_KEY, "preto");
    onStorage({ key: THEME_KEY });
    expect(root.attrs.get("data-theme")).toBe("preto");
    storage.removeItem(THEME_KEY);
    onStorage({ key: THEME_KEY });
    expect(root.attrs.has("data-theme")).toBe(false);
  });
});

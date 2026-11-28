import { describe, expect, it } from "vitest";

import {
  applyTheme,
  nextTheme,
  readTheme,
  saveTheme,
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
} as unknown as Storage;

function fakeRoot(): ThemeRoot & { attrs: Map<string, string> } {
  const attrs = new Map<string, string>();
  return {
    attrs,
    setAttribute: (name, value) => void attrs.set(name, value),
    removeAttribute: (name) => void attrs.delete(name),
    style: { colorScheme: "" },
  };
}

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

  it("aplica o tema no html com o esquema de cores certo", () => {
    const root = fakeRoot();
    applyTheme("preto", root);
    expect(root.attrs.get("data-theme")).toBe("preto");
    expect(root.style.colorScheme).toBe("dark");
    applyTheme("branco", root);
    expect(root.style.colorScheme).toBe("light");
    applyTheme("auto", root);
    expect(root.attrs.has("data-theme")).toBe(false);
    expect(root.style.colorScheme).toBe("light dark");
  });

  it("o atalho percorre os temas em ordem e volta ao começo", () => {
    expect(nextTheme("auto")).toBe("mata-claro");
    expect(nextTheme("preto")).toBe("auto");
  });

  it("o script de antes da pintura aplica o tema salvo e não quebra sem armazenamento", () => {
    const run = (storage: Storage) => {
      const root = fakeRoot();
      new Function("localStorage", "document", THEME_BOOT_SCRIPT)(storage, {
        documentElement: root,
      });
      return root;
    };
    expect(run(memoryStorage({ [THEME_KEY]: "mata-escuro" })).attrs.get("data-theme")).toBe(
      "mata-escuro",
    );
    expect(run(memoryStorage({ [THEME_KEY]: "<script>" })).attrs.has("data-theme")).toBe(false);
    expect(run(blocked).attrs.has("data-theme")).toBe(false);
  });
});

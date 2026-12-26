import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

import { APP_BACKGROUND } from "@/lib/theme";

import manifest from "./manifest";

const PUBLIC_DIR = fileURLToPath(new URL("../../public", import.meta.url));

// Largura e altura do cabeçalho IHDR de um PNG (bytes 16–23).
function pngSize(path: string): string {
  const bytes = readFileSync(path);
  expect(bytes.subarray(1, 4).toString("ascii")).toBe("PNG");
  return `${bytes.readUInt32BE(16)}x${bytes.readUInt32BE(20)}`;
}

describe("manifest", () => {
  const data = manifest();

  it("descreve o app instalável em pt-BR", () => {
    expect(data).toMatchObject({
      name: "Carteira Pessoal",
      short_name: "Carteira",
      start_url: "/",
      scope: "/",
      display: "standalone",
      lang: "pt-BR",
      dir: "ltr",
    });
  });

  it("usa o fundo do tema Mata claro", () => {
    expect(data.theme_color).toBe(APP_BACKGROUND.light);
    expect(data.background_color).toBe(APP_BACKGROUND.light);
  });

  it("as cores batem com o --bg de globals.css", () => {
    const css = readFileSync(fileURLToPath(new URL("./globals.css", import.meta.url)), "utf-8");
    const light = css.match(/^:root,\s*\[data-theme="mata-claro"\] \{\s*--bg: (#[0-9a-f]{6});/m);
    const dark = css.match(/:root:not\(\[data-theme\]\) \{\s*--bg: (#[0-9a-f]{6});/);
    expect(light?.[1]).toBe(APP_BACKGROUND.light);
    expect(dark?.[1]).toBe(APP_BACKGROUND.dark);
  });

  it("tem ícones 192, 512 e maskable", () => {
    const icons = data.icons ?? [];
    const any = icons.filter((icon) => icon.purpose === "any" && icon.type === "image/png");
    expect(any.map((icon) => icon.sizes).sort()).toEqual(["192x192", "512x512"]);
    const maskable = icons.filter((icon) => icon.purpose === "maskable");
    expect(maskable).toHaveLength(1);
    expect(maskable[0].sizes).toBe("512x512");
  });

  it.each(manifest().icons ?? [])("o ícone $src existe com o tamanho declarado", (icon) => {
    expect(icon.src.startsWith("/icons/")).toBe(true);
    const path = `${PUBLIC_DIR}${icon.src}`;
    if (icon.type === "image/png") {
      expect(pngSize(path)).toBe(icon.sizes);
    } else {
      expect(readFileSync(path, "utf-8")).toContain("<svg");
    }
  });

  it("os atalhos abrem telas que existem", () => {
    const shortcuts = data.shortcuts ?? [];
    expect(shortcuts).not.toHaveLength(0);
    for (const { url } of shortcuts) {
      const page = new URL(`.${url.split("?")[0]}/page.tsx`, import.meta.url);
      expect(readFileSync(fileURLToPath(page), "utf-8")).toContain("export default");
    }
  });

  it("o arquivo compartilhado cai na rota que o service worker conhece", () => {
    const action = data.share_target?.action ?? "";
    expect(readFileSync(`${PUBLIC_DIR}/sw.js`, "utf-8")).toContain(`"${action}"`);
    const route = new URL(`.${action}/route.ts`, import.meta.url);
    expect(readFileSync(fileURLToPath(route), "utf-8")).toContain("export function POST");
  });

  it("o ícone da Apple tem 180 px", () => {
    expect(pngSize(fileURLToPath(new URL("./apple-icon.png", import.meta.url)))).toBe("180x180");
  });
});

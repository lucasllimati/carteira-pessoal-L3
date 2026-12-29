import { existsSync, readdirSync, readFileSync } from "node:fs";
import { join, sep } from "node:path";

import { describe, expect, it } from "vitest";

import { DESTINATIONS, SECTIONS } from "@/components/nav-items";

const APP = join(process.cwd(), "src", "app");
const guide = readFileSync(join(process.cwd(), "..", "..", "docs", "telas.md"), "utf8");
const headings = guide.split("\n").filter((line) => line.startsWith("#"));

/** Cada pasta com `page.tsx` é uma tela. */
const routes = readdirSync(APP, { recursive: true, withFileTypes: true })
  .filter((entry) => entry.isDirectory())
  .map((entry) => join(entry.parentPath, entry.name))
  .filter((folder) => existsSync(join(folder, "page.tsx")))
  .map((folder) => folder.slice(APP.length).split(sep).join("/"));

describe("docs/telas.md, o guia das telas", () => {
  it("tem uma seção para cada tela do app", () => {
    const missing = ["/", ...routes].filter(
      (route) => !headings.some((line) => line.includes(`(\`${route}\`)`)),
    );
    expect(missing).toEqual([]);
  });

  it("não descreve tela que não existe", () => {
    const written = headings.flatMap((line) => /\(`(\/[^`]*)`\)/.exec(line)?.[1] ?? []);
    expect(written.filter((route) => route !== "/" && !routes.includes(route))).toEqual([]);
  });

  it("traz todas as abas do menu e de Finanças", () => {
    const menu = [...DESTINATIONS, ...SECTIONS.flat()].map((tab) => tab.href);
    expect(menu.filter((href) => !guide.includes(`(\`${href}\`)`))).toEqual([]);
    const finance = readFileSync(join(APP, "financas", "finance-view.tsx"), "utf8");
    const start = finance.indexOf("const TABS");
    const tabs = finance.slice(start, finance.indexOf("};", start));
    const labels = [...tabs.matchAll(/label: "([^"]+)"/g)].map((match) => match[1]);
    expect(labels.length).toBeGreaterThan(10);
    expect(labels.filter((label) => !headings.includes(`### ${label}`))).toEqual([]);
  });
});

import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { describe, expect, it } from "vitest";

import { CARD } from "./ui";

/**
 * Guarda do padrão visual: cartão e botão principal vêm de `ui.ts`. Copiar as classes à
 * mão era o que deixava botões lado a lado com alturas diferentes.
 */
const SRC = join(__dirname, "..");
const files = readdirSync(SRC, { recursive: true, encoding: "utf8" })
  .filter((file) => file.endsWith(".tsx") && !file.endsWith(".test.tsx"))
  .map((file) => relative(SRC, join(SRC, file)).replaceAll("\\", "/"));
const literals = (file: string) =>
  [...readFileSync(join(SRC, file), "utf8").matchAll(/"([^"\n]*)"/g)].map((m) => m[1].split(" "));
const has = (classes: string[], wanted: string[]) => wanted.every((c) => classes.includes(c));

/** Cartões ainda à mão; a lista só pode diminuir. */
const CARDS_LEFT = [
  "app/proventos/income-analysis.tsx",
  "components/concentration-card.tsx",
  "components/contribution-plan-card.tsx",
  "components/region-target-card.tsx",
];
/** Formulários de entrada: botão mais alto de propósito. */
const BUTTONS_LEFT = ["app/redefinir-senha/reset-view.tsx", "components/auth-screen.tsx"];

describe("padrão visual", () => {
  it("lê os arquivos da interface", () => {
    expect(files.length).toBeGreaterThan(100);
  });

  it("nenhum cartão copia as classes de CARD", () => {
    const base = CARD.split(" ").filter((c) => !c.startsWith("gap-"));
    const found = files.filter((file) => literals(file).some((c) => has(c, base)));
    expect(found.filter((file) => !CARDS_LEFT.includes(file))).toEqual([]);
  });

  it("nenhum botão principal é montado à mão", () => {
    const base = ["bg-brand", "text-on-brand", "rounded-full", "hover:bg-brand-strong"];
    const found = files.filter((file) => literals(file).some((c) => has(c, base)));
    expect(found.filter((file) => !BUTTONS_LEFT.includes(file))).toEqual([]);
  });
});

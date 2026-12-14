import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";

import { describe, expect, it } from "vitest";

const CSS = readFileSync(fileURLToPath(new URL("./globals.css", import.meta.url)), "utf8");
const BACKGROUNDS = ["--surface", "--bg", "--mist"] as const;
// Valores e variações aparecem em 12 px: folga acima dos 4,5 do WCAG AA (revisão
// 2026-12-14, contraste do verde perto do limite).
const MIN_TEXT_CONTRAST = 5;

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = Number.parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function contrast(a: string, b: string): number {
  const [high, low] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (high + 0.05) / (low + 0.05);
}

/** Cada bloco de tokens que define `--gain`, com as cores em hex dele. */
function themes(): { name: string; tokens: Map<string, string> }[] {
  return CSS.split(/\n(?=\S[^\n]*\{)/)
    .map((block) => ({
      name: block.trim().split("{")[0].trim(),
      tokens: new Map(
        [...block.matchAll(/(--[\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)].map((m) => [m[1], m[2]]),
      ),
    }))
    .filter((theme) => theme.tokens.has("--gain"));
}

describe("tokens de ganho e perda", () => {
  it("acha os temas", () => {
    expect(themes().length).toBeGreaterThanOrEqual(5);
  });

  it.each(themes().map((t) => [t.name, t.tokens] as const))(
    "%s: ganho e perda passam de 5:1 em todos os fundos",
    (_name, tokens) => {
      for (const color of ["--gain", "--loss"]) {
        for (const background of BACKGROUNDS) {
          const bg = tokens.get(background);
          if (!bg) continue;
          expect(
            contrast(tokens.get(color)!, bg),
            `${color} em ${background}`,
          ).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST);
        }
      }
    },
  );
});

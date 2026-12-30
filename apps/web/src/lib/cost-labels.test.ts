import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

/**
 * Guarda de vocabulário (revisão 2026-12-23, D6): o que a pessoa pagou pelo que ainda tem
 * é "Valor aplicado (custo)" em toda tela; "Investido hoje" é o valor de hoje. Antes o
 * mesmo número se chamava "Custo na bolsa", "Investido", "Aplicado em ativos" e outros.
 */
const SRC = join(__dirname, "..");
const files = readdirSync(SRC, { recursive: true, encoding: "utf8" })
  .filter((file) => /\.tsx?$/.test(file) && !/\.test\.tsx?$/.test(file))
  .map((file) => ({ file, text: readFileSync(join(SRC, file), "utf8") }));

const OLD_NAMES = [
  "Custo na bolsa",
  "Custo da carteira",
  "Aplicado em ativos",
  // o rótulo solto "Investido" (não "Investido hoje" nem "Investidor")
  /["'>]\s*Investido\s*["'<]/,
];

describe("nome do custo nas telas", () => {
  it("lê os arquivos da interface", () => {
    expect(files.length).toBeGreaterThan(100);
  });

  it.each(OLD_NAMES.map((name) => [String(name), name] as const))(
    "nenhuma tela usa o nome antigo %s",
    (_label, name) => {
      const found = files.filter(({ text }) =>
        typeof name === "string" ? text.includes(name) : name.test(text),
      );
      expect(found.map(({ file }) => file)).toEqual([]);
    },
  );

  it("as telas de custo dizem Valor aplicado (custo)", () => {
    for (const file of [
      "app/carteira/positions-view.tsx",
      "app/overview-hero.tsx",
      "app/analise/analysis-view.tsx",
      "app/ativo/asset-view.tsx",
      "lib/class-boxes.ts",
      "app/cadastro/profile-table.tsx",
      "app/familia/shared-portfolio.tsx",
    ]) {
      expect(readFileSync(join(SRC, file), "utf8"), file).toContain("Valor aplicado");
    }
  });
});

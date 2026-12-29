import { describe, expect, it } from "vitest";

import { changeText } from "./entry-changes";

const text = (field: string, before: string | null, after: string | null, hidden = false) =>
  changeText({ changed_at: "2026-11-10T12:00:00Z", field, before, after }, "BRL", hidden);

describe("o que mudou num lançamento", () => {
  it("diz de quanto para quanto, e esconde os valores", () => {
    expect(text("amount", "-50.00", "-51.00")).toMatch(/^Valor: de .*50,00 para .*51,00$/);
    expect(text("amount", "-50.00", "-51.00", true)).not.toMatch(/\d/);
    expect(text("posted_on", "2026-11-10", "2026-11-12")).toBe(
      "Data: de 10/11/2026 para 12/11/2026",
    );
  });

  it("diz as escolhas em palavras", () => {
    expect(text("category_id", null, "Mercado")).toBe("Categoria: de sem categoria para Mercado");
    expect(text("reconciled", "false", "true")).toBe("Marcado como conferido");
    expect(text("transfer_id", "x", null)).toBe("Deixou de ser transferência");
    expect(text("is_fixed", "true", null)).toContain("volta a valer");
    expect(text("title", null, null)).toBe("O nome mudou");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ContributionMonth } from "@/lib/api";

import { ContributionProgress } from "./contribution-plan-card";

const month = (name: string, planned: string | null, done: string): ContributionMonth => ({
  month: name,
  planned,
  done,
  stocks: done,
  holdings: "0.00",
});
const html = (months: ContributionMonth[], hidden = false) =>
  renderToStaticMarkup(
    <ContributionProgress months={months} currency="BRL" hidden={hidden} />,
  ).replace(/\u00a0/g, " ");

describe("ContributionProgress", () => {
  it("mostra o feito, o planejado, o que falta e quantos meses cumpriram", () => {
    const page = html([
      month("2026-02", "1000.00", "1200.00"),
      month("2026-03", "1000.00", "300.00"),
      month("2026-04", "1000.00", "600.00"),
    ]);

    for (const text of ["R$ 600,00", "R$ 1.000,00", "Faltam", "R$ 400,00", "Cumpriu 1 de 2 meses"])
      expect(page).toContain(text);
  });

  it("sem plano mostra só o feito", () => {
    const page = html([month("2026-03", null, "5.00"), month("2026-04", null, "600.00")]);

    expect(page).toContain("R$ 600,00");
    expect(page).not.toMatch(/Faltam|Cumpriu \d/);
  });

  it("no primeiro mês com plano não há mês fechado para contar", () => {
    expect(html([month("2026-03", null, "0.00"), month("2026-04", "10.00", "10.00")])).not.toMatch(
      /Cumpriu \d/,
    );
  });

  it("com os valores ocultos não mostra dinheiro nem se cumpriu", () => {
    for (const done of ["600.00", "1200.00"]) {
      const page = html(
        [month("2026-03", "1000.00", done), month("2026-04", "1000.00", done)],
        true,
      );

      expect(page).not.toMatch(/600|400|200|1\.000/);
      expect(page).not.toMatch(/falta|cumpri/i);
    }
  });
});

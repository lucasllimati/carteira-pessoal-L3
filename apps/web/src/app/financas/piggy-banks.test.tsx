import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PiggyBanks as Banks } from "@/lib/api";

import { PiggyBanks } from "./piggy-banks";

const BANKS: Banks = {
  per_month: "400.00",
  saved: "900.00",
  items: [
    {
      forecast_id: "a",
      name: "IPVA",
      category_id: "c",
      amount: "1200.00",
      due: "2027-03",
      months_left: 3,
      saved: "0.00",
      missing: "1200.00",
      per_month: "400.00",
    },
    {
      forecast_id: "b",
      name: "Seguro",
      category_id: "c",
      amount: "900.00",
      due: "2027-01",
      months_left: 1,
      saved: "900.00",
      missing: "0.00",
      per_month: "0.00",
    },
  ],
};
const show = (banks: Banks, hidden = false) =>
  renderToStaticMarkup(<PiggyBanks banks={banks} hidden={hidden} onSaved={async () => {}} />);
const text = (html: string) =>
  html
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("cofrinho dos gastos do ano", () => {
  it("diz quanto guardar no mês e em cada gasto", () => {
    const shown = text(show(BANKS));

    expect(shown).toContain("Guardar neste mês R$ 400,00");
    expect(shown).toContain("R$ 400,00 por mês");
    expect(shown).toContain("3 meses para guardar");
    expect(shown).toContain("✓ Guardado");
  });

  it("com tudo guardado, não pede nada", () => {
    expect(text(show({ ...BANKS, per_month: "0.00" }))).toContain("já está tudo guardado");
  });

  it("oculto, não mostra valor, progresso nem situação", () => {
    const html = show(BANKS, true);

    expect(text(html)).not.toMatch(/\d+,\d\d/);
    expect(html).not.toContain("progressbar");
    expect(html).not.toContain("✓");
  });

  it("sem gasto fora do mensal, o cartão não aparece", () => {
    expect(show({ items: [], per_month: "0.00", saved: "0.00" })).toBe("");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PersonalInflation } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";

import { inflationText, PersonalInflationCard } from "./personal-inflation";

const DATA: PersonalInflation = {
  first: "2025-12",
  last: "2026-11",
  before: "1200.00",
  now: "1293.60",
  pct: "7.8",
  ipca_pct: "4.6",
  categories: [
    { category_id: "m", before: "1200.00", now: "1000.00", pct: "-16.7" },
    { category_id: null, before: "0.00", now: "293.60", pct: null },
  ],
};
const show = (data: PersonalInflation | null, hidden = false) =>
  renderToStaticMarkup(
    <PersonalInflationCard
      data={data}
      categories={[{ id: "m", name: "Mercado" }] as FinanceCategory[]}
      hidden={hidden}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("inflação pessoal", () => {
  it("diz em palavras o que mudou, com e sem o IPCA", () => {
    expect(inflationText("7.8", "4.6")).toBe(
      "Seu gasto subiu 7,8%; os preços do país subiram 4,6% (IPCA).",
    );
    expect(inflationText("-2.0", null)).toBe("Seu gasto caiu 2,0%.");
    expect(inflationText("0.0", "0.0")).toContain("ficou igual");
  });

  it("mostra o total e cada categoria", () => {
    const shown = show(DATA);

    expect(shown).toContain("Total R$ 1.200,00 R$ 1.293,60 ▲ +7,8%");
    expect(shown).toContain("Mercado R$ 1.200,00 R$ 1.000,00 ▼ −16,7%");
    expect(shown).toContain("Sem categoria R$ 0,00 R$ 293,60 novo");
  });

  it("oculto, não mostra valor nem porcentagem", () => {
    const shown = show(DATA, true);

    expect(shown).not.toMatch(/\d,\d/);
    expect(shown).not.toMatch(/[▲▼]/);
  });

  it("com pouco histórico, diz o que falta", () => {
    expect(show(null)).toContain("24 meses seguidos");
  });
});

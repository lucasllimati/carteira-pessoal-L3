import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { TreasuryRates } from "@/lib/api";

import { RatesCard } from "./rates-card";

const DATA: TreasuryRates = {
  on_date: "2026-12-30",
  reference: null,
  items: [
    {
      bond: "ipca",
      name: "Tesouro IPCA+ 2035",
      maturity: "2035-05-15",
      rate: "7.41",
      price: "2657.02",
      last_month: "7.44",
      last_year: null,
      history: [
        { date: "2026-11-30", rate: "7.44" },
        { date: "2026-12-30", rate: "7.41" },
      ],
    },
  ],
};
const text = (data: TreasuryRates) =>
  renderToStaticMarkup(<RatesCard data={data} />)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

it("mostra a taxa, a mudança em pontos, o preço e o gráfico", () => {
  const shown = text(DATA);
  expect(shown).toContain(
    "IPCA+ 2035 vence em 15/05/2035 IPCA + 7,41% -0,03 — R$ 2.657,02 Tesouro IPCA+ 2035, mês a mês",
  );
});

it("sem resposta do Tesouro, diz isso", () => {
  expect(text({ on_date: null, reference: null, items: [] })).toContain("não respondeu agora");
});

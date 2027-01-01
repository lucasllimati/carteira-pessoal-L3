import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import type { Basket, Prices } from "@/lib/api";

import { BasketCard } from "./basket-card";
import { PriceGroupsCard } from "./price-groups-card";

vi.mock("@/components/confirm-dialog", () => ({ useConfirm: () => async () => true }));

const text = (node: React.ReactNode) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

const PRICES: Prices = {
  month: "2026-11",
  month_pct: "0.36",
  year_pct: "4.82",
  own_pct: "5.92",
  own_months: 3,
  groups: [
    {
      group: "general",
      month_pct: "0.36",
      year_pct: "4.82",
      weight: "100.0",
      own_share: null,
      categories: [],
    },
    {
      group: "food",
      month_pct: "1.70",
      year_pct: "7.54",
      weight: "21.7",
      own_share: "40.5",
      categories: ["Mercado"],
    },
  ],
};
const BASKET: Basket = {
  items: [
    {
      name: "Arroz 5 kg",
      quantity: "2",
      prices: [
        { id: "a", on_date: "2026-11-05", price: "20.00" },
        { id: "b", on_date: "2026-12-05", price: "25.00" },
      ],
    },
  ],
  points: [
    { month: "2026-11", index: "100.00", cost: "40.00" },
    { month: "2026-12", index: "125.00", cost: "50.00" },
  ],
};

it("põe o bolso da pessoa ao lado do país, e o peso de cada um", () => {
  const shown = text(<PriceGroupsCard data={PRICES} hidden={false} />);
  expect(shown).toMatch(/No país \(IPCA\) \+4,82%.*No seu bolso \+5,92% com os gastos de 3 meses/);
  expect(shown).toContain("Alimentação e bebidas Mercado +7,54% +1,7% 21,7% 40,5%");
  expect(shown).not.toContain("Sem grupo certo");
});

it("oculto, não mostra o peso nem o número da pessoa", () => {
  const shown = text(<PriceGroupsCard data={PRICES} hidden />);
  expect(shown).not.toMatch(/40,5|5,92/);
  expect(shown).toContain("+4,82%");
});

it("sem resposta do IBGE, diz isso", () => {
  expect(text(<PriceGroupsCard data={null} hidden={false} />)).toContain("não respondeu");
});

it("a cesta mostra quanto mudou, o custo do mês e cada produto", () => {
  const show = (hidden: boolean) =>
    text(<BasketCard data={BASKET} hidden={hidden} reload={async () => undefined} />);
  expect(show(false)).toMatch(/Desde novembro de 2026 \+25,0%.*A cesta do mês custa R\$ 50,00/);
  expect(show(false)).toMatch(/Arroz 5 kg 2 por mês · 05\/12\/2026 \+25,0% R\$ 25,00/);
  expect(show(true)).not.toMatch(/R\$ \d/);
});

it("a cesta vazia convida a começar", () => {
  const empty = { items: [], points: [] };
  expect(text(<BasketCard data={empty} hidden={false} reload={async () => undefined} />)).toContain(
    "Anotar o primeiro produto",
  );
});

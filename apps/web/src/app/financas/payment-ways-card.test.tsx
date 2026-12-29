import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { FinanceAccount, PaymentWays } from "@/lib/api";

import { PaymentWaysList } from "./payment-ways-card";

const data: PaymentWays = {
  spent: [
    { way: "card", account_id: "c", total: "75.00", installments: "25.00", count: 2 },
    { way: "pix", account_id: "a", total: "25.00", installments: "0.00", count: 1 },
  ],
  saved: [{ account_id: "a", category_id: "x", saved: "500.00", returned: "40.00" }],
};
const shown = (hidden: boolean) =>
  renderToStaticMarkup(
    <PaymentWaysList
      data={data}
      accounts={[{ id: "c", name: "Roxo", institution: "nubank" } as FinanceAccount]}
      categories={[]}
      hidden={hidden}
      onEntries={() => undefined}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

it("mostra a forma, o banco do cartão, as parcelas e o investido à parte", () => {
  const text = shown(false);
  expect(text).toMatch(/R\$ 100,00.*Cartão de crédito R\$ 75,00 75%/);
  expect(text).toMatch(/Roxo · Nubank.*à vista R\$ 50,00 · parcelas R\$ 25,00/);
  expect(text).toMatch(/Investido ou guardado R\$ 500,00.*Voltaram R\$ 40,00/);
});

it("com os valores ocultos, nem o valor nem a parte aparecem", () => {
  expect(shown(true)).not.toMatch(/75|100,00|500,00/);
});

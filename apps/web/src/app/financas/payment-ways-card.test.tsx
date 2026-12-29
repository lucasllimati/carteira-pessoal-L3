import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { FinanceAccount, PaymentWays } from "@/lib/api";

import { PaymentWaysList } from "./payment-ways-card";

const data: PaymentWays = {
  spent: [
    { way: "card", account_id: "c", total: "75.00", installments: "25.00", count: 2, entries: [] },
    {
      way: "pix",
      account_id: "a",
      total: "25.00",
      installments: "0.00",
      count: 1,
      entries: [
        {
          id: "1",
          description: "Pagamento efetuado|Loja",
          title: null,
          posted_on: "2026-12-07",
          amount: "-25.00",
          chosen: null,
          learned: true,
        },
      ],
    },
  ],
  saved: [{ account_id: "a", category_id: "x", saved: "500.00", returned: "40.00" }],
};
const shown = (hidden: boolean) =>
  renderToStaticMarkup(
    <PaymentWaysList
      data={data}
      before={{ spent: [{ ...data.spent[0], total: "60.00" }], saved: [] }}
      month="2026-12"
      onChanged={async () => undefined}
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

it("deixa trocar a forma de cada lançamento fora do cartão", () => {
  const text = shown(false);
  expect(text.match(/Ver e trocar a forma/g)).toHaveLength(1);
  expect(text).toMatch(
    /07\/12\/2026 · -?R\$ 25,00.*igual ao último que você marcou.*Automático.*Pix.*Boleto/,
  );
});

import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { BillPayment } from "@/lib/api";

import { BillPaymentsList } from "./bill-payments";

const item = {
  transaction: {
    id: "t",
    amount: "-300.00",
    currency: "BRL",
    posted_on: "2026-12-05",
    description: "Pagamento de fatura",
  },
  card_ids: ["c"],
  card_id: "c",
} as unknown as BillPayment;

it("mostra o pagamento e só os cartões que podem ser", () => {
  const html = (hidden: boolean) =>
    renderToStaticMarkup(
      <BillPaymentsList
        items={[item]}
        accounts={[
          { id: "c", name: "Cartão A" },
          { id: "x", name: "Conta B" },
        ]}
        hidden={hidden}
        onMark={async () => {}}
      />,
    );
  expect(html(false)).toMatch(/Pagamento de fatura.*300,00.*Cartão A.*É a fatura deste cartão/);
  expect(html(false)).not.toContain("Conta B");
  expect(html(true)).not.toContain("300,00");
});

import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { CardInvoice, FinanceAccount } from "@/lib/api";

import { CardDebtList } from "./card-debt";
import { InvoiceSourceCard } from "./invoice-source";

const card = { id: "c", name: "Cartão azul" } as FinanceAccount;
const invoice = (month: string, total: string, paid: string, status: CardInvoice["status"]) =>
  ({ month, total, paid, status, due: `${month}-15` }) as CardInvoice;
const text = (node: React.ReactNode) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

it("soma o que falta das faturas e deixa a paga de fora", () => {
  const items = [
    { card, invoice: invoice("2027-01", "42.90", "0.00", "open") },
    { card, invoice: invoice("2026-12", "100.00", "60.00", "overdue") },
    { card, invoice: invoice("2026-11", "80.00", "80.00", "paid") },
  ];
  const shown = text(<CardDebtList items={items} hidden={false} />);
  expect(shown).toMatch(/R\$ 82,90.*Venceu em 15\/12\/2026.*R\$ 40,00.*vence em 15\/01\/2027/);
  expect(text(<CardDebtList items={items} hidden />)).not.toContain("82,90");
  expect(text(<CardDebtList items={[items[2]]} hidden={false} />)).toBe("");
});

it("a fatura com escolhas diferentes diz quantas", () => {
  const data = {
    chosen_id: null,
    chosen: 2,
    purchases: 5,
    flows: [],
    options: [],
    withdrawal_ids: [],
  };
  const shown = (chosen: number) =>
    text(
      <InvoiceSourceCard
        data={{ ...data, chosen }}
        money={(v) => v}
        busy={false}
        note={null}
        onChoose={async () => undefined}
      />,
    );
  expect(shown(2)).toContain("2 de 5 compras com escolha própria");
  expect(shown(0)).not.toContain("escolha própria");
});

import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { BankPreview } from "@/lib/api";

import { LinkPreview } from "./link-preview";

const ITEM: BankPreview = {
  external_id: "1",
  name: "Nubank conta",
  new_account: true,
  inserted: 1,
  already: 2,
  unread: 0,
  currency: "BRL",
  balance: "1000.00",
  bank_balance: "1000.00",
  lines: [{ posted_on: "2026-12-05", description: "Salário", amount: "700.00" }],
};
const show = (item: BankPreview, hidden = false) =>
  renderToStaticMarkup(<LinkPreview items={[item]} hidden={hidden} />)
    .replace(/<[^>]+>/g, " ")
    .replace(/[\s\u00a0]+/g, " ");

it("diz o que entra, o que já está e se o saldo bate", () => {
  const page = show(ITEM);
  expect(page).toContain("Nada foi gravado ainda");
  expect(page).toContain("Entra 1 lançamento. 2 já estão no app.");
  expect(page).toContain("R$ 1.000,00, igual ao do banco.");
  expect(page).toContain("05/12/2026 Salário");
});

it("mostra a diferença do saldo e respeita os valores ocultos", () => {
  expect(show({ ...ITEM, bank_balance: "900.00" })).toContain("No banco: R$ 900,00");
  expect(show(ITEM, true)).not.toContain("1.000,00");
});

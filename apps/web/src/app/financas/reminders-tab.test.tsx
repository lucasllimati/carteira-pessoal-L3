import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { FinanceTransaction } from "@/lib/api";

import { ReminderList } from "./reminders-tab";

const item = {
  id: "1",
  account_id: "a",
  posted_on: "2026-01-10",
  amount: "-80.00",
  currency: "BRL",
  description: "Jantar",
  title: null,
  transfer_id: null,
  reminder: "Dividir",
  reminder_on: "2026-01-20",
  related: ["Bia"],
} as unknown as FinanceTransaction;
const shown = (items: FinanceTransaction[], hidden = false) =>
  renderToStaticMarkup(
    <ReminderList
      items={items}
      accounts={[]}
      hidden={hidden}
      busy={false}
      onOpen={() => undefined}
      onDone={() => undefined}
      onLater={() => undefined}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

it("diz o que rever, de qual lançamento, com quem e se passou do dia", () => {
  expect(shown([item])).toMatch(
    /Para agora Dividir Jantar.*com Bia Era para rever em 20\/01\/2026/,
  );
  expect(shown([{ ...item, reminder_on: null }])).toContain("Sem dia marcado");
  expect(shown([item], true)).not.toContain("80,00");
  expect(shown([])).toContain("Nenhum lembrete");
});

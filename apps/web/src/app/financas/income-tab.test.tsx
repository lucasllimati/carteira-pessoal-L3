import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IncomeCard } from "@/lib/by-income";
import { formatMoney } from "@/lib/format";

import { ExpensePicker, Income } from "./income-tab";

const item = (id: string, name: string, amount: string, chosen = false) => ({
  id,
  name,
  amount,
  chosen,
  date: "2026-12-05",
  part: false,
});
const card = (more: Partial<IncomeCard> = {}): IncomeCard => ({
  key: "s",
  name: "Salário",
  date: "2026-12-05",
  total: "1000.00",
  spent: "240.00",
  stored: "0.00",
  left: "760.00",
  kind: "income",
  groups: [
    {
      key: "card:v",
      label: "Cartão Visa",
      amount: "200.00",
      items: [item("a", "Loja", "150.00"), item("b", "Posto", "50.00")],
    },
    {
      key: "c",
      label: "Cuidados",
      amount: "40.00",
      items: [item("h", "Barbearia", "40.00", true)],
    },
  ],
  open: ["a", "b"],
  done: false,
  ...more,
});
const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const show = (one: IncomeCard, hidden = false) =>
  text(
    <Income
      card={one}
      money={(value) => formatMoney(value, "BRL", hidden)}
      busy={false}
      onConfirm={() => undefined}
      onChoose={() => undefined}
    />,
  );

describe("uma renda e o que ela pagou", () => {
  it("mostra o cartão como grupo e o gasto sozinho pelo nome", () => {
    expect(show(card())).toMatch(/Cartão Visa · 2 lançamentos R\$ 200,00 Loja/);
    expect(show(card())).toMatch(/Barbearia 05\/12\/2026 · Cuidados · ✓ conferido R\$ 40,00/);
    expect(show(card())).toContain("Está certo");
  });

  it("conferida, troca o botão pelo aviso; o que já tinha não tem botão", () => {
    const done = show(card({ open: [], done: true }));
    expect(done).toContain("Tudo conferido");
    expect(done).not.toContain("Está certo");
    expect(show(card({ kind: "had", open: [] }))).not.toContain("Escolher gastos");
  });

  it("oculto, não mostra nenhum valor", () => {
    expect(show(card(), true)).not.toMatch(/\d,\d{2}/);
  });
});

it("a escolha soma os marcados e avisa quando passa", () => {
  const choice = { date: "2026-12-05", from: "Salário", mine: true };
  const html = renderToStaticMarkup(
    <ExpensePicker
      choices={[
        { ...choice, id: "a", name: "Aluguel", amount: "120.00" },
        { ...choice, id: "b", name: "Corte", amount: "40.00", mine: false },
      ]}
      available="100.00"
      money={(value) => formatMoney(value, "BRL")}
      hidden={false}
      busy={false}
      onSave={async () => undefined}
    />,
  );
  expect(html).toMatch(/Passou R\$\s20,00/);
  expect(html).not.toContain('disabled=""');
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Receivable } from "@/lib/api";

import { SettleForm } from "./settle-panel";

const item = (id: string, who: string | null, amount: string): Receivable =>
  ({
    id,
    who,
    note: `gasto ${id}`,
    amount,
    currency: "BRL",
    monthly: false,
    since: "2026-11-10",
    expense: null,
  }) as Receivable;
const shown = (open: Receivable[], who: string | null = null) =>
  renderToStaticMarkup(
    <SettleForm
      source={{ body: { income_id: "i" }, title: "Pix", amount: "500.00", who }}
      open={open}
      onNew={async () => "n"}
      onDone={async () => {}}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("acerto com a pessoa", () => {
  it("mostra o valor do Pix e tudo o que falta, com a escolha da pessoa", () => {
    const text = shown([item("1", "Bia", "200.00"), item("2", "Caio", "80.00")]);
    expect(text).toMatch(/Pix: R\$ 500,00/);
    expect(text).toMatch(/De quem é este dinheiro\?/);
    expect(text).toMatch(/gasto 1.*200,00.*gasto 2.*80,00/);
  });

  it("o crédito de alguém já abre só com o que é dela", () => {
    const text = shown([item("1", "Bia", "200.00"), item("2", "Caio", "80.00")], "bia");
    expect(text).toContain("gasto 1");
    expect(text).not.toContain("gasto 2");
  });

  it("sem nada a receber, diz como começar", () => {
    expect(shown([])).toMatch(/dizer de quem são os gastos.*Lançar o que falta receber/);
  });
});

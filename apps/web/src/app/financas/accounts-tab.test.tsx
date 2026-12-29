import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FinanceAccount } from "@/lib/api";

import { AccountCard } from "./accounts-tab";

const account: FinanceAccount = {
  id: "a1",
  name: "Conta principal",
  institution: "inter",
  kind: "checking",
  currency: "BRL",
  opening_balance: "1000.00",
  opening_date: "2026-10-01",
  last4: "1234",
  balance: "2500.50",
  bank_balance: null,
  bank_balance_date: null,
  archived: false,
  transactions: 3,
  closing_day: null,
  due_day: null,
  credit_limit: null,
  payment_account_id: null,
  source: "manual",
};

function render(overrides: Partial<FinanceAccount> = {}, hidden = false) {
  return renderToStaticMarkup(
    <AccountCard
      account={{ ...account, ...overrides }}
      hidden={hidden}
      onEdit={() => undefined}
      onChanged={async () => undefined}
    />,
  );
}

describe("AccountCard", () => {
  it("mostra o banco, o final, o nome e o saldo em destaque", () => {
    const html = render();
    expect(html).toContain("final 1234");
    expect(html).toContain("Conta principal");
    expect(html).toContain("2.500,50");
    expect(html).toContain("text-2xl");
  });

  it("diz de onde vem a conta e só deixa apagar a que não está ligada ao banco", () => {
    expect(render()).toContain("Manual");
    expect(render()).toContain("Apagar Conta principal");
    expect(render({ source: "file" })).toContain("Arquivo");
    expect(render({ source: "bank_off" })).toContain("Apagar Conta principal");
    const linked = render({ source: "bank" });
    expect(linked).toContain("Open Finance");
    expect(linked).toContain("desligue antes na aba Bancos");
    expect(linked).not.toContain("Apagar Conta principal");
  });

  it("concorda o plural dos lançamentos", () => {
    expect(render({ transactions: 1 })).toContain("1 lançamento ·");
    expect(render({ transactions: 0 })).toContain("0 lançamentos");
    expect(render({ transactions: 3 })).toContain("3 lançamentos");
  });

  it("marca a conta arquivada com a palavra", () => {
    expect(render({ archived: true })).toContain("arquivada");
    expect(render()).not.toContain("arquivada");
  });

  it("com os valores ocultos esconde o saldo e o saldo inicial", () => {
    const html = render({}, true);
    expect(html).not.toContain("2.500,50");
    expect(html).not.toContain("1.000,00");
    expect(html).toContain("Conta principal");
  });

  it("deixa editar e apagar pelo nome da conta", () => {
    const html = render();
    expect(html).toContain('aria-label="Editar Conta principal"');
    expect(html).toContain('aria-label="Apagar Conta principal"');
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { ConfirmProvider } from "@/components/confirm-dialog";
import type { BankOverview, FinanceAccount } from "@/lib/api";

import { Banks } from "./banks-tab";

const show = (data: BankOverview) =>
  renderToStaticMarkup(
    <ConfirmProvider>
      <Banks
        data={data}
        accounts={[
          { id: "a", name: "Minha conta", kind: "checking", last4: "1234" } as FinanceAccount,
          { id: "b", name: "Cartão da casa", kind: "credit_card", last4: null } as FinanceAccount,
        ]}
        hidden={false}
        onChanged={vi.fn()}
      />
    </ConfirmProvider>,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

describe("Bancos", () => {
  it("desligado, explica e pede o aceite", () => {
    const page = show({ connected: false, links: [] });
    expect(page).toContain("Aceito que o extrato");
    expect(page).toContain("Client Secret");
    expect(page).not.toContain("Item ID");
  });

  it("ligado, mostra cada conta, desde quando e o que renovar", () => {
    const link = {
      id: "1",
      account_id: "a",
      bank: "Nubank",
      since: "2026-12-01",
      status: "renew" as const,
      synced_at: "2026-12-27T12:00:00Z",
      due: false,
    };
    const page = show({ connected: true, links: [link] });
    expect(page).toContain("Minha conta");
    expect(page).toContain("Conta · final 1234 · Nubank");
    expect(page).toContain("desde 01/12/2026");
    expect(page).toContain("Mudar nome");
    expect(page).not.toContain("Todas (");
    expect(page).toContain("A autorização venceu");
    expect(page).toContain("Item ID");
    expect(page).not.toContain("Aceito que");
  });

  it("com mais de um tipo, oferece o filtro e põe as contas antes dos cartões", () => {
    const link = (id: string) => ({
      id,
      account_id: id,
      bank: "Nubank",
      since: "2026-12-01",
      status: "ok" as const,
      synced_at: "2026-12-27T12:00:00Z",
      due: false,
    });
    const page = show({ connected: true, links: [link("b"), link("a")] });
    expect(page).toContain("Todas (2)");
    expect(page).toContain("Cartões (1)");
    expect(page.indexOf("Minha conta")).toBeLessThan(page.indexOf("Cartão da casa"));
  });
});

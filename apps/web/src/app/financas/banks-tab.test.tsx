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
        accounts={[{ id: "a", name: "Minha conta" } as FinanceAccount]}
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
    expect(page).toContain("Nubank · desde 01/12/2026");
    expect(page).toContain("A autorização venceu");
    expect(page).toContain("Item ID");
    expect(page).not.toContain("Aceito que");
  });
});

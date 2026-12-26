import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { ConfirmProvider } from "@/components/confirm-dialog";
import type { Account, AdminPerson } from "@/lib/api";

import { AdminView } from "./admin-view";
import { PersonItem } from "./people-card";

let account: Account = { email: "ana@example.com" };
vi.mock("@/components/portfolio-provider", () => ({
  usePortfolio: () => ({ session: { kind: "signed-in", account }, retry: vi.fn() }),
}));

const BIA: AdminPerson = {
  id: "1",
  email: "bia@example.com",
  created_at: "2026-12-01T12:00:00Z",
  admin: false,
  two_factor: true,
  passkeys: 0,
  devices: [{ device: "Chrome no Windows", last_seen_at: "2026-12-24T12:00:00Z" }],
};
const item = (change: Partial<AdminPerson>) =>
  renderToStaticMarkup(
    <ConfirmProvider>
      <PersonItem person={{ ...BIA, ...change }} onChanged={vi.fn()} onLocked={vi.fn()} />
    </ConfirmProvider>,
  );

describe("tela Administração", () => {
  it("quem não administra só vê o caminho de volta", () => {
    account = { email: "ana@example.com", two_factor: true };
    const page = renderToStaticMarkup(<AdminView />);
    expect(page).toContain("de quem cuida do servidor");
    expect(page).not.toContain("senha");
  });

  it("sem a verificação em duas etapas, leva a ligar", () => {
    account = { email: "ana@example.com", admin: true, two_factor: false };
    expect(renderToStaticMarkup(<AdminView />)).toContain('href="/conta?aba=seguranca"');
  });

  it("oferece só o que serve para a pessoa", () => {
    expect(item({})).toContain("Perdeu o celular");
    expect(item({})).toContain("Desconectar aparelhos");
    expect(item({ two_factor: false, devices: [] })).not.toContain("Perdeu o celular");
    expect(item({ two_factor: false, devices: [] })).not.toContain("Desconectar aparelhos");
  });

  it("não age na conta de quem administra", () => {
    const admin = item({ admin: true });
    expect(admin).toContain("por comando no servidor");
    expect(admin).not.toContain("Esqueceu a senha");
  });
});

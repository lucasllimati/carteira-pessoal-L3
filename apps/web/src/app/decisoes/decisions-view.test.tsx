import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";

import type { PurchaseReason } from "@/lib/api";

import { Diary } from "./decisions-view";

vi.mock("@/components/confirm-dialog", () => ({ useConfirm: () => async () => true }));

const item = (patch: Partial<PurchaseReason>): PurchaseReason => ({
  id: "a",
  ticker: "ITSA4",
  bought_on: "2026-01-10",
  reason: "Dividendos",
  reread_on: "2099-06-01",
  action: "buy",
  state: "done",
  wait_until: null,
  exit_rule: null,
  verdict: null,
  lesson: null,
  reviewed_on: null,
  ...patch,
});
const text = (items: PurchaseReason[], owned: string[] = []) =>
  renderToStaticMarkup(
    <Diary items={items} owned={owned} busy={false} error={null} run={async () => true} />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");

it("separa espera, revisão e o resto, cada um com a sua ação", () => {
  const shown = text([
    item({ id: "1", ticker: "WEGE3", state: "waiting", wait_until: "2099-01-01" }),
    item({ id: "2", ticker: "BBAS3", reread_on: "2026-02-01" }),
    item({ id: "3", verdict: "partly", reviewed_on: "2026-06-01", lesson: "Tive pressa" }),
  ]);
  expect(shown).toMatch(/Em espera.*Espere até 01\/01\/2099.*Fiz antes do prazo.*Desisti/);
  expect(shown).toMatch(/Para rever agora.*Hora de reler.*Já reli/);
  expect(shown).toMatch(/Em parte · revista em 01\/06\/2026 Tive pressa/);
});

it("diário vazio mostra os ativos sem motivo, para começar por eles", () => {
  const shown = text([], ["ITSA4"]);
  expect(shown).toMatch(/Ativos sem motivo escrito.*ITSA4/);
  expect(shown).not.toContain("Decisões anotadas");
});

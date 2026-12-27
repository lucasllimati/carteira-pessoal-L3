import { describe, expect, it } from "vitest";

import type { FinanceAccount } from "./api";
import { closeChecklist } from "./close-checklist";

const account = { id: "a" } as FinanceAccount;
const clean: Parameters<typeof closeChecklist>[0] = {
  month: "2026-11",
  summary: { accounts: [account], to_reconcile: 0, incomplete: [] },
  closing: { as_of: "2026-11-30", accounts: [{ difference: "0.00", checked_on: "2026-11-30" }] },
  due: [{ state: "posted" }, { state: "skipped" }, { state: "arrived" }],
  statementMissing: false,
  estimatedIncome: false,
  uncategorized: false,
};
const open = (input: Partial<typeof clean>) =>
  closeChecklist({ ...clean, ...input })
    .filter((item) => !item.done)
    .map((item) => item.text);

describe("o que falta conferir no mês", () => {
  it("tudo certo: as linhas aparecem feitas", () => {
    expect(open({})).toEqual([]);
    expect(closeChecklist(clean).map((item) => item.id)).toEqual([
      "statements",
      "resolve",
      "categories",
      "bills",
      "balances",
    ]);
  });

  it("junta tudo o que falta", () => {
    expect(
      open({
        summary: {
          accounts: [account],
          to_reconcile: 2,
          incomplete: [
            { month: "2026-10", accounts: ["x", "y"] },
            { month: "2026-11", accounts: ["x"] },
          ],
        },
        due: [{ state: "open" }, { state: "posted" }],
        statementMissing: true,
        estimatedIncome: true,
        uncategorized: true,
      }),
    ).toEqual([
      "1 conta com possível falta de extrato",
      "2 lançamentos para resolver",
      "Há gastos sem categoria",
      "1 conta fixa sem lançamento",
      "Extrato da B3 do mês por importar",
      "Há provento com o valor estimado do anúncio",
    ]);
  });

  it("saldo só conta conferido no último dia e igual ao do banco", () => {
    const accounts = [
      { difference: "0.00", checked_on: "2026-11-30" },
      { difference: "0.00", checked_on: "2026-11-15" },
      { difference: "3.10", checked_on: "2026-11-30" },
      { difference: null, checked_on: null },
    ];
    expect(open({ closing: { as_of: "2026-11-30", accounts } })).toEqual([
      "3 saldos para conferir com o banco",
    ]);
  });

  it("sem Finanças, nada do dia a dia aparece", () => {
    const summary = { accounts: [], to_reconcile: 0, incomplete: [] };
    expect(
      closeChecklist({ ...clean, summary, due: [], closing: { as_of: "", accounts: [] } }),
    ).toEqual([]);
    expect(closeChecklist({ ...clean, summary: null, due: null, closing: null })).toEqual([]);
  });
});

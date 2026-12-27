import { describe, expect, it } from "vitest";

import type { PortfolioIssue } from "./api";
import { pendingGroups, type PendingSources } from "./pending";

const nothing: PendingSources = {
  issues: [],
  events: null,
  overdue: [],
  sources: [],
  reminders: [],
  newFiles: 0,
};

describe("pendências num lugar só", () => {
  it("sem nada, nenhum grupo", () => {
    expect(pendingGroups(nothing, false)).toEqual([]);
  });

  it("vencido primeiro, um item por ativo e só a fonte que parou", () => {
    const issue = { kind: "loan_return", ticker: "PETR4", trade_id: "t" } as PortfolioIssue;
    const groups = pendingGroups(
      {
        issues: [issue, { ...issue, kind: "cost_pending" }],
        events: {
          items: [],
          costs: [],
          failed: [],
          skipped: [],
          offers: [],
          official: true,
        },
        overdue: [
          {
            id: "d",
            kind: "darf",
            date: "2026-11-30",
            title: "DARF de outubro",
            amount: "120.00",
            currency: "BRL",
            estimated: false,
          },
        ],
        sources: [
          { id: "backup", label: "Backup", ok: false, detail: "Atrasado", action: null },
          { id: "bancos", label: "Bancos", ok: true, detail: "Certo", action: null },
        ],
        reminders: [{ id: "r", text: "Reler PETR4", href: "/ativo?codigo=PETR4" }],
        newFiles: 2,
      },
      true,
    );
    expect(groups.map((g) => g.id)).toEqual(["vencido", "carteira", "fontes", "lembretes"]);
    expect(groups[0].items[0].detail).not.toContain("120");
    expect(groups[1].items).toHaveLength(1);
    expect(groups[1].items[0].detail).toContain("possível empréstimo");
    expect(groups[2].items.map((i) => i.text)).toEqual(["2 arquivos novos na sua pasta", "Backup"]);
  });
});

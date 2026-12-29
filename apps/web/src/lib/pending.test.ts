import { describe, expect, it } from "vitest";

import type { PortfolioIssue } from "./api";
import { pendingBadge, pendingCount, pendingGroups, type PendingSources } from "./pending";

const nothing: PendingSources = {
  issues: [],
  events: null,
  overdue: [],
  sources: [],
  reminders: [],
  newFiles: 0,
  staleBoxes: [],
  overLimit: [],
  finance: { toResolve: 0, due: 0, found: 0, remind: 0, missing: [] },
};

describe("pendências num lugar só", () => {
  it("caixinha sem saldo novo há tempo pede a atualização", () => {
    const stale = [{ id: "b", name: "Cofrinho", as_of: "2026-10-01" }];
    const [group] = pendingGroups({ ...nothing, staleBoxes: stale }, false);
    expect(group.items[0]).toMatchObject({
      text: "Atualizar o saldo de Cofrinho",
      detail: "Você informou o último em 01/10/2026.",
      href: "/renda-fixa#caixinhas",
    });
  });

  it("o que passa do limite da pessoa vira uma pendência só", () => {
    const over = ["ITSA4 com 32%", "FIIs com 60%"];
    const [group] = pendingGroups({ ...nothing, overLimit: over }, false);
    expect(group.items).toHaveLength(1);
    expect(group.items[0]).toMatchObject({
      text: "2 itens acima do seu limite de concentração",
      detail: "ITSA4 com 32%, FIIs com 60%",
      href: "/analise/risco",
    });
  });

  it("investimento vencido e ainda aberto pede o resgate", () => {
    const [group] = pendingGroups(
      {
        ...nothing,
        overdue: [
          {
            id: "h",
            kind: "maturity",
            date: "2026-12-10",
            title: "LCI",
            amount: null,
            currency: "BRL",
            estimated: true,
          },
        ],
      },
      false,
    );
    expect(group.id).toBe("vencido");
    expect(group.items[0]).toMatchObject({ text: "LCI já venceu", action: "Registrar" });
  });

  it("Finanças mostra só o que tem algo a fazer", () => {
    const groups = pendingGroups(
      { ...nothing, finance: { toResolve: 4, due: 0, found: 1, remind: 0, missing: [] } },
      false,
    );
    expect(groups.map((g) => g.id)).toEqual(["financas"]);
    expect(groups[0].items.map((i) => i.text)).toEqual([
      "4 lançamentos do mês para resolver",
      "1 gasto que se repete e ainda não é conta fixa",
    ]);
  });

  it("sem nada, nenhum grupo", () => {
    expect(pendingGroups(nothing, false)).toEqual([]);
  });

  it("vencido primeiro, um item por ativo e só a fonte que parou", () => {
    const issue = { kind: "loan_return", ticker: "PETR4", trade_id: "t" } as PortfolioIssue;
    const groups = pendingGroups(
      {
        ...nothing,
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

  it("a conta que não veio aparece com o nome e o dia, antes das contagens", () => {
    const bill = {
      recurring_id: "r1",
      description: "Academia",
      date: "2026-12-10",
      amount: "-90.00",
    };
    const finance = { toResolve: 1, due: 0, found: 0, remind: 0, missing: [bill] };
    const groups = pendingGroups({ ...nothing, finance }, false);
    expect(groups[0].items.map((item) => item.text)).toEqual([
      "Academia não apareceu no extrato",
      "1 lançamento do mês para resolver",
    ]);
    expect(groups[0].items[0].detail).toContain("Era para 10/12/2026. Se foi cancelada");
    expect(pendingCount(groups)).toBe(2);
  });

  it("o selo do menu não passa de dois dígitos", () => {
    expect([pendingBadge(7), pendingBadge(99), pendingBadge(100)]).toEqual(["7", "99", "99+"]);
  });
});

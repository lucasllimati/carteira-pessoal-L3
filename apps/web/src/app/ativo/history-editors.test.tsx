import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { CorporateEventItem, IncomeEventItem } from "@/lib/api";

import { EventEditor, IncomeEditor } from "./history-editors";

const mock = vi.hoisted(() => ({ state: { kind: "loading" } as unknown }));

vi.mock("@/components/use-resource", () => ({
  useResource: () => ({ state: mock.state, reload: async () => undefined }),
}));

function income(overrides: Partial<IncomeEventItem> = {}): IncomeEventItem {
  return {
    id: "p1",
    pay_date: "2024-11-27",
    ex_date: null,
    ticker: "TAEE4",
    kind: "jcp",
    amount: "4.86",
    quantity: "50",
    currency: "BRL",
    source: "import",
    gross_amount: null,
    per_share: null,
    per_unit: null,
    reimbursement: false,
    import_file_name: "movimentacao.xlsx",
    created_at: "2026-12-01T10:00:00Z",
    edited_at: null,
    ...overrides,
  };
}

function event(overrides: Partial<CorporateEventItem> = {}): CorporateEventItem {
  return {
    id: "e1",
    event_date: "2025-05-29",
    ticker: "BBAS3",
    kind: "subscription",
    quantity: "166",
    currency: "BRL",
    unit_cost: null,
    cost_pending: true,
    manual: false,
    import_file_name: "movimentacao.xlsx",
    created_at: "2026-12-01T10:00:00Z",
    ...overrides,
  };
}

const noop = async () => undefined;

describe("IncomeEditor", () => {
  beforeEach(() => {
    mock.state = { kind: "loading" };
  });

  it("enquanto carrega, avisa e não mostra o formulário", () => {
    const html = renderToStaticMarkup(<IncomeEditor id="p1" onChanged={noop} />);
    expect(html).toContain("Carregando o provento");
    expect(html).not.toContain("Salvar alterações");
  });

  it("abre o provento do extrato com a data com opcional e o botão de excluir", () => {
    mock.state = { kind: "ready", data: { events: [income()] } };
    const html = renderToStaticMarkup(<IncomeEditor id="p1" onChanged={noop} />);
    expect(html).toContain("Data com (opcional)");
    expect(html).toContain("Salvar alterações");
    expect(html).toContain("movimentacao.xlsx");
    expect(html).toContain("Excluir provento");
  });

  it("o estimado não tem formulário: só explica e deixa excluir", () => {
    mock.state = { kind: "ready", data: { events: [income({ source: "auto" })] } };
    const html = renderToStaticMarkup(<IncomeEditor id="p1" onChanged={noop} />);
    expect(html).toContain("estimativa");
    expect(html).not.toContain("Salvar alterações");
    expect(html).toContain("Excluir provento");
  });

  it("provento que sumiu da lista: avisa em vez de abrir um formulário vazio", () => {
    mock.state = { kind: "ready", data: { events: [income({ id: "outro" })] } };
    const html = renderToStaticMarkup(<IncomeEditor id="p1" onChanged={noop} />);
    expect(html).toContain("Não achei este lançamento");
    expect(html).not.toContain("Salvar alterações");
  });
});

describe("EventEditor", () => {
  it("abre o evento do extrato para corrigir ou excluir", () => {
    mock.state = { kind: "ready", data: [event()] };
    const html = renderToStaticMarkup(<EventEditor id="e1" onChanged={noop} />);
    expect(html).toContain("Salvar alterações");
    expect(html).toContain("Excluir evento");
    expect(html).toContain("movimentacao.xlsx");
    expect(html).toContain('value="BBAS3"');
  });

  it("evento que sumiu da lista: avisa", () => {
    mock.state = { kind: "ready", data: [event({ id: "outro" })] };
    const html = renderToStaticMarkup(<EventEditor id="e1" onChanged={noop} />);
    expect(html).toContain("Não achei este lançamento");
  });
});

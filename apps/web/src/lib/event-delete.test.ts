import { describe, expect, it } from "vitest";

import type { CorporateEventItem } from "./api";
import { eventDeleteNote, eventDeleteQuestion } from "./event-delete";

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

describe("eventDeleteQuestion", () => {
  it("pergunta pelo evento com o ativo e a data, sem valores", () => {
    expect(eventDeleteQuestion(event())).toBe("Excluir a subscrição de BBAS3 em 29/05/2025?");
  });

  it.each([
    ["split", "Excluir o desdobro de BBAS3 em 29/05/2025?"],
    ["reverse_split", "Excluir o grupamento de BBAS3 em 29/05/2025?"],
    ["bonus", "Excluir a bonificação de BBAS3 em 29/05/2025?"],
  ] as const)("usa o artigo certo para %s", (kind, expected) => {
    expect(eventDeleteQuestion(event({ kind }))).toBe(expected);
  });
});

describe("eventDeleteNote", () => {
  it("de arquivo: refaz a posição e avisa que importar de novo não traz de volta", () => {
    const note = eventDeleteNote(event());

    expect(note).toContain("preço médio do ativo são refeitos");
    expect(note).toContain("Importar movimentacao.xlsx de novo");
    expect(note).toContain("não o traz de volta");
    expect(note).not.toContain("Não dá para desfazer");
  });

  it("de arquivo: diz como trazer de volta", () => {
    expect(eventDeleteNote(event())).toContain('use "Trazer de volta"');
  });

  it("de arquivo com custo informado: avisa que o custo se perde, sem o valor", () => {
    const note = eventDeleteNote(event({ unit_cost: "12.34", cost_pending: false }));

    expect(note).toContain("O custo por ação que você informou se perde.");
    expect(note).not.toMatch(/12[.,]34/);
  });

  it("de arquivo sem custo informado: não fala em custo perdido", () => {
    expect(eventDeleteNote(event())).not.toContain("se perde");
  });

  it("de arquivo sem o nome: fala em 'o arquivo'", () => {
    expect(eventDeleteNote(event({ import_file_name: null }))).toContain(
      "Importar o arquivo de novo",
    );
  });

  it("manual: não dá para desfazer e não fala em arquivo", () => {
    const note = eventDeleteNote(event({ manual: true, import_file_name: null }));

    expect(note).toContain("Não dá para desfazer");
    expect(note).not.toContain("Importar");
  });

  it("manual com custo: não promete trazer de volta nem fala em arquivo", () => {
    const note = eventDeleteNote(event({ manual: true, import_file_name: null, unit_cost: "1.5" }));

    expect(note).not.toContain("Trazer de volta");
    expect(note).not.toContain("se perde");
  });
});

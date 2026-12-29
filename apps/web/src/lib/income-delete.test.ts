import { describe, expect, it } from "vitest";

import type { IncomeEventItem } from "./api";
import { incomeDeleteNote, incomeDeleteQuestion } from "./income-delete";

function income(overrides: Partial<IncomeEventItem> = {}): IncomeEventItem {
  return {
    id: "p1",
    pay_date: "2023-06-30",
    ex_date: null,
    ticker: "BBAS3",
    kind: "jcp",
    amount: "35.00",
    quantity: "35",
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

describe("exclusão de provento", () => {
  it("pergunta pelo ativo e pela data do pagamento", () => {
    expect(incomeDeleteQuestion(income())).toBe("Excluir o provento de BBAS3 pago em 30/06/2023?");
  });

  it("avisa que o do arquivo não volta ao importar de novo, com o nome do arquivo", () => {
    const note = incomeDeleteNote(income());
    expect(note).toContain("movimentacao.xlsx");
    expect(note).toContain("não traz de volta");
  });

  it("do arquivo sem nome conhecido fala 'o arquivo'", () => {
    expect(incomeDeleteNote(income({ import_file_name: null }))).toContain("Importar o arquivo");
  });

  it("o estimado é dispensado e o manual não tem volta", () => {
    expect(incomeDeleteNote(income({ source: "auto" }))).toContain("A busca e a conferência");
    expect(incomeDeleteNote(income({ source: "manual" }))).toContain("30 dias na Lixeira");
  });
});

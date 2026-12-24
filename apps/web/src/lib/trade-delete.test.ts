import { describe, expect, it, vi } from "vitest";

import type { TradeItem } from "./api";
import { deleteAndRefresh, deleteNote, deleteQuestion } from "./trade-delete";

function trade(overrides: Partial<TradeItem> = {}): TradeItem {
  return {
    id: "t1",
    trade_date: "2025-08-22",
    ticker: "ITSA4",
    side: "buy",
    quantity: "166",
    unit_price: "19.69",
    fees: "0.00",
    total: "3268.54",
    currency: "BRL",
    source: "import",
    import_id: "i1",
    import_file_name: "movimentacao.xlsx",
    created_at: "2026-12-01T10:00:00Z",
    edited_at: null,
    is_settlement_date: true,
    institution: null,
    accepts_shortfall: false,
    ...overrides,
  };
}

describe("deleteQuestion", () => {
  it("pergunta pela compra com o ativo e a data, sem valores", () => {
    expect(deleteQuestion(trade())).toBe("Excluir a compra de ITSA4 em 22/08/2025?");
  });

  it("pergunta pela venda quando é venda", () => {
    expect(deleteQuestion(trade({ side: "sell" }))).toBe("Excluir a venda de ITSA4 em 22/08/2025?");
  });
});

describe("deleteNote", () => {
  it("de arquivo: sai da carteira e do preço médio, e importar de novo não traz de volta", () => {
    const note = deleteNote(trade());

    expect(note).toContain("preço médio");
    expect(note).toContain("movimentacao.xlsx");
    expect(note).toContain("não traz de volta");
  });

  it("compra: refaz o resultado das vendas seguintes; venda: as cotas voltam e o imposto muda", () => {
    expect(deleteNote(trade())).toContain("resultado das vendas seguintes é refeito");
    const sale = deleteNote(trade({ side: "sell" }));
    expect(sale).toContain("As cotas voltam para a posição");
    expect(sale).toContain("imposto");
    expect(sale).not.toContain("sai da carteira");
  });

  it("de arquivo sem nome: fala só de o arquivo", () => {
    expect(deleteNote(trade({ import_file_name: null }))).toContain("Importar o arquivo de novo");
  });

  it("à mão: avisa que não dá para desfazer", () => {
    const note = deleteNote(trade({ source: "manual", import_id: null, import_file_name: null }));

    expect(note).toContain("preço médio");
    expect(note).toContain("Não dá para desfazer");
    expect(note).not.toContain("arquivo");
  });
});

describe("deleteAndRefresh", () => {
  it("exclui e depois atualiza, nessa ordem", async () => {
    const calls: string[] = [];
    const outcome = await deleteAndRefresh(
      async () => void calls.push("excluir"),
      async () => void calls.push("atualizar"),
    );

    expect(outcome).toEqual({ ok: true });
    expect(calls).toEqual(["excluir", "atualizar"]);
  });

  it("se a API recusar, mostra a mensagem dela e não atualiza", async () => {
    const refresh = vi.fn();
    const outcome = await deleteAndRefresh(
      () =>
        Promise.reject(
          new Error("Não dá para excluir: vendas posteriores dependem deste lançamento."),
        ),
      refresh,
    );

    expect(outcome).toEqual({
      ok: false,
      deleted: false,
      message: "Não dá para excluir: vendas posteriores dependem deste lançamento.",
    });
    expect(refresh).not.toHaveBeenCalled();
  });

  it("erro sem mensagem vira texto padrão", async () => {
    const outcome = await deleteAndRefresh(
      () => Promise.reject("falhou"),
      () => undefined,
    );

    expect(outcome).toEqual({ ok: false, deleted: false, message: "Não foi possível excluir." });
  });

  it("se só a atualização falhar, avisa que a exclusão valeu", async () => {
    const outcome = await deleteAndRefresh(
      async () => undefined,
      () => Promise.reject(new Error("rede")),
    );

    expect(outcome).toMatchObject({ ok: false, deleted: true });
    expect(outcome.ok === false && outcome.message).toContain("A exclusão foi feita");
  });
});

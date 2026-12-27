import { describe, expect, it } from "vitest";

import type { MissingEvent } from "./api";
import { draftInput, eventReason, newDraft, searchGaps } from "./event-search";

const item: MissingEvent = {
  ticker: "ITSA4",
  ex_date: "2024-12-03",
  kind: "bonus",
  sure: false,
  currency: "BRL",
  held: "73",
  quantity: "3",
  exact: "3.65",
  unit_cost: null,
  notice_url: null,
};

describe("busca de eventos", () => {
  it("explica a conta e a fração", () => {
    expect(eventReason(item, false)).toBe(
      "Você tinha 73 antes dele. A conta dá 3,65: a B3 vende a fração em leilão e paga em dinheiro.",
    );
    expect(eventReason({ ...item, exact: "3" }, false)).toBe("Você tinha 73 antes dele.");
    expect(eventReason(item, true)).not.toMatch(/73|3,65/);
  });

  it("monta o pedido com o que a pessoa ajustou", () => {
    expect(draftInput(item, { ...newDraft(item), quantity: "3,65", cost: "13,56" })).toEqual({
      input: {
        event_date: "2024-12-03",
        ticker: "ITSA4",
        kind: "bonus",
        quantity: "3.65",
        currency: "BRL",
        unit_cost: "13.56",
      },
    });
  });

  it("sem valor fica pendente e no desdobro o valor não vai", () => {
    expect(draftInput(item, newDraft(item))).toMatchObject({ input: { unit_cost: null } });
    const split = { ...newDraft(item), kind: "split" as const, cost: "13,56" };
    expect(draftInput(item, split)).toMatchObject({ input: { kind: "split", unit_cost: null } });
  });

  it("recusa quantidade e valor inválidos", () => {
    for (const quantity of ["", "0", "-1", "abc"]) {
      expect(draftInput(item, { ...newDraft(item), quantity })).toEqual({
        error: "ITSA4: quantidade inválida.",
      });
    }
    expect(draftInput(item, { ...newDraft(item), cost: "x" })).toEqual({
      error: "ITSA4: valor por ação inválido.",
    });
  });

  it("diz o que não deu para conferir", () => {
    const result = { items: [], failed: [], skipped: [], official: true, costs: [], offers: [] };
    expect(searchGaps(result)).toEqual([]);
    expect(
      searchGaps({
        items: [],
        failed: ["ITSA4", "KLBN4"],
        skipped: ["XPTO3"],
        official: false,
        costs: [],
        offers: [],
      }),
    ).toEqual([
      "A B3 não respondeu tudo agora. Tente de novo em alguns minutos.",
      "Sem o histórico de ITSA4, KLBN4 agora: podem faltar eventos deles.",
      "1 ativo além do limite de 100 por busca.",
    ]);
  });
});

import { describe, expect, it } from "vitest";

import type { IncomeCheck, IncomeDateChange } from "./api";
import {
  checkSummary,
  chosenDates,
  dateKey,
  fixableItems,
  historyMessage,
  missingItems,
  paidOnExDate,
  periodOf,
} from "./income-check";

function result(extra: Partial<IncomeCheck> = {}): IncomeCheck {
  return {
    start: "2025-01-01",
    items: [],
    dates: [],
    checked: ["ITSA4"],
    failed: [],
    skipped: [],
    disclaimer: "",
    ...extra,
  };
}

function change(...ids: string[]): IncomeDateChange {
  return {
    ids,
    ticker: "AESB3",
    currency: "BRL",
    pay_date: "2022-09-30",
    com_date: "2022-09-01",
    ex_date: "2022-09-02",
    quantity: "411",
    per_share: "0.10",
    expected: "41.10",
    gross: null,
    recorded: "41.10",
  };
}

const item = {
  ticker: "ITSA4",
  currency: "BRL" as const,
  status: "missing" as const,
  ex_date: "2026-03-02",
  pay_date: null,
  quantity: "100",
  per_share: "0.2",
  expected: "20.00",
  recorded: null,
  gross: null,
  fix_id: null,
};

describe("checkSummary", () => {
  it("sem diferença", () => {
    expect(checkSummary(result())).toBe("Nenhuma diferença encontrada (1 ativo conferido).");
  });

  it("conta as diferenças e avisa quem falhou", () => {
    expect(
      checkSummary(result({ items: [item, item], checked: ["A", "B"], failed: ["PETR4"] })),
    ).toBe(
      "2 diferenças para revisar (2 ativos conferidos). O Yahoo não respondeu para PETR4: tente de novo mais tarde.",
    );
  });

  it("avisa das datas com que dá para completar", () => {
    expect(checkSummary(result({ dates: [change("a1"), change("b1")] }))).toBe(
      "Nenhuma diferença encontrada (1 ativo conferido). 2 datas com para completar.",
    );
    expect(checkSummary(result({ dates: [change("a1")] }))).toContain("1 data com para completar.");
  });

  it("carteira sem ativos", () => {
    expect(checkSummary(result({ checked: [] }))).toBe(
      "Nenhum ativo para conferir nesta carteira.",
    );
  });
});

describe("o que o app pode acertar", () => {
  const fixed = { ...item, status: "different" as const, recorded: "33.00", fix_id: "a1" };
  const items = [item, { ...item, expected: null }, fixed, { ...fixed, fix_id: null }];

  it("separa o que falta do que tem total fixo", () => {
    expect(missingItems(items)).toEqual([item]);
    expect(fixableItems(items)).toEqual([fixed]);
  });

  it("conta o que foi gravado", () => {
    const base = { created: 0, removed: 0, corrected: 0, dated: 0, failed: [], skipped: [] };
    expect(historyMessage({ ...base, created: 366, corrected: 2 })).toBe(
      "366 proventos estimados lançados. 2 proventos passaram a ser por cota.",
    );
    expect(historyMessage({ ...base, created: 1, removed: 1 })).toBe(
      "1 provento estimado lançado. 1 estimado antigo saiu: não batia com o histórico ou com a posição.",
    );
    expect(historyMessage(base)).toBe(
      "Nada novo para gravar. Os estimados que você excluiu não voltam.",
    );
    expect(historyMessage({ ...base, dated: 3 })).toBe(
      "3 proventos ganharam a data com. Valor e pagamento não mudaram.",
    );
  });
});

describe("as datas com escolhidas", () => {
  const changes = [change("a1", "a2"), change("b1"), change("c1")];

  it("leva todos os lançamentos de cada pagamento marcado, com a data com vista", () => {
    expect(chosenDates(changes, new Set()).map((c) => c.id)).toEqual(["a1", "a2", "b1", "c1"]);
    expect(chosenDates(changes, new Set())[0]).toEqual({ id: "a1", com_date: "2022-09-01" });
  });

  it("deixa de fora o que a pessoa desmarcou, pela chave do pagamento", () => {
    expect(dateKey(changes[0]!)).toBe("a1");
    expect(chosenDates(changes, new Set(["a1", "c1"])).map((c) => c.id)).toEqual(["b1"]);
  });

  it("respeita o teto por pedido sem partir um pagamento ao meio", () => {
    const many = Array.from({ length: 999 }, (_, i) => change(`id-${i}`));
    const chosen = chosenDates([...many, change("x1", "x2"), change("y1")], new Set());
    expect(chosen).toHaveLength(999); // x1 e x2 não cabem juntos: o pagamento fica de fora
  });
});

describe("paidOnExDate", () => {
  it("reconhece o pagamento que ficou na data-ex, também depois de um fim de semana", () => {
    expect(paidOnExDate({ ex_date: "2026-11-30", pay_date: "2026-12-01" })).toBe(true);
    expect(paidOnExDate({ ex_date: "2026-11-27", pay_date: "2026-11-30" })).toBe(true);
  });

  it("não confunde com o dia do pagamento de verdade", () => {
    expect(paidOnExDate({ ex_date: "2026-11-30", pay_date: "2026-12-04" })).toBe(false);
    expect(paidOnExDate({ ex_date: null, pay_date: "2026-12-04" })).toBe(false);
  });
});

describe("periodOf", () => {
  const none = { start: "", end: "" };
  it("o mês passado inteiro, também na virada do ano", () => {
    expect(periodOf("last", "2027-01-01", none)).toEqual({
      months: 1,
      start: "2026-12-01",
      end: "2026-12-31",
    });
    expect(periodOf("last", "2027-03-31", none)).toMatchObject({ end: "2027-02-28" });
  });
  it("datas livres só completas e em ordem", () => {
    const today = "2027-01-10";
    expect(periodOf("recent", today, none)).toEqual({ months: 2 });
    expect(periodOf("240", today, none)).toEqual({ months: 240 });
    expect(periodOf("dates", today, { start: "", end: today })).toBeNull();
    expect(periodOf("dates", today, { start: "2027-01-09", end: "2027-01-02" })).toBeNull();
    expect(periodOf("dates", today, { start: "2027-01-02", end: "2027-01-09" })).toEqual({
      months: 1,
      start: "2027-01-02",
      end: "2027-01-09",
    });
  });
});

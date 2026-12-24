import { describe, expect, it } from "vitest";

import type { AssetHistoryRow } from "./api";
import {
  countHistory,
  filterHistory,
  editKind,
  editNoun,
  historyKindText,
  historySourceText,
  incomeMismatch,
  totalFees,
  tradeTotal,
} from "./asset-history";

const row: AssetHistoryRow = {
  id: "r1",
  day: "2022-06-06",
  kind: "buy",
  source: "note",
  quantity: "50",
  held: "53",
  currency: "BRL",
  unit_price: "16.10",
  amount: "805.00",
  fees: "0.00",
  average: "16.13",
  result: null,
  cost_pending: false,
  income_kind: null,
  held_on: null,
  note: null,
};
const income: AssetHistoryRow = {
  ...row,
  kind: "income",
  source: "import",
  quantity: "58",
  held: "68",
  income_kind: "jcp",
  held_on: "2022-06-30",
};

describe("histórico do ativo", () => {
  it("nomeia o passo e a origem", () => {
    expect(historyKindText(row)).toBe("Compra");
    expect(historyKindText({ ...row, kind: "reverse_split" })).toBe("Grupamento");
    expect(historyKindText(income)).toBe("JCP");
    expect(historyKindText({ ...income, income_kind: "outro" })).toBe("Provento");
    expect(historyKindText({ ...income, income_kind: "rendimento", code: "HGLG13" })).toBe(
      "Rendimento de subscrição (HGLG13)",
    );
    expect(historySourceText(row)).toBe("nota de corretagem");
  });

  it("a origem traz a corretora quando a pessoa informou", () => {
    expect(historySourceText({ ...row, institution: "XP" })).toBe("nota de corretagem, XP");
    expect(historySourceText({ ...row, institution: null })).toBe("nota de corretagem");
  });

  it("aponta o provento pago por outra quantidade", () => {
    expect(incomeMismatch(income)).toBe(true);
    expect(incomeMismatch({ ...income, held: "58.0" })).toBe(false);
    expect(incomeMismatch({ ...income, quantity: null })).toBe(false);
    expect(incomeMismatch(row)).toBe(false);
  });

  it("a fração fora do pagamento não é diferença; uma ação inteira é", () => {
    expect(incomeMismatch({ ...income, quantity: "52", held: "52.1" })).toBe(false);
    expect(incomeMismatch({ ...income, quantity: "52.1", held: "52" })).toBe(false);
    expect(incomeMismatch({ ...income, quantity: "52", held: "53" })).toBe(true);
    expect(incomeMismatch({ ...income, quantity: "52.3", held: "52.1" })).toBe(true);
    expect(incomeMismatch({ ...income, quantity: "0", held: "0.5" })).toBe(true);
    expect(incomeMismatch({ ...income, currency: "USD", quantity: "1", held: "1.5" })).toBe(true);
  });

  it("o botão de editar chama a linha pelo nome comum, não pela sigla", () => {
    expect(editNoun(row)).toBe("compra");
    expect(editNoun({ ...row, kind: "sell" })).toBe("venda");
    expect(editNoun({ ...row, kind: "reverse_split" })).toBe("grupamento");
    expect(editNoun({ ...income, income_kind: "jcp" })).toBe("provento");
  });

  it("cada linha abre o formulário do seu tipo, sem sair da tela", () => {
    expect(editKind(row)).toBe("trade");
    expect(editKind({ ...row, kind: "sell" })).toBe("trade");
    expect(editKind(income)).toBe("income");
    for (const kind of ["split", "reverse_split", "bonus", "subscription"] as const) {
      expect(editKind({ ...row, kind })).toBe("event");
    }
  });
});

describe("filtros e custos do histórico", () => {
  const sell: AssetHistoryRow = { ...row, id: "s1", kind: "sell", amount: "500.00", fees: "1.25" };
  const sub: AssetHistoryRow = { ...row, id: "u1", kind: "subscription", fees: null };
  const split: AssetHistoryRow = { ...row, id: "d1", kind: "split", amount: null, fees: null };
  const bonus: AssetHistoryRow = { ...row, id: "b1", kind: "bonus", amount: null, fees: null };
  const rows = [{ ...row, fees: "4.99" }, sell, sub, split, bonus, income];

  it("conta e filtra por grupo, com desdobramento e bonificação juntos", () => {
    expect(countHistory(rows)).toEqual({
      all: 6,
      buy: 1,
      sell: 1,
      subscription: 1,
      event: 2,
      income: 1,
    });
    expect(filterHistory(rows, "event").map((r) => r.id)).toEqual(["d1", "b1"]);
    expect(filterHistory(rows, "all")).toHaveLength(6);
    expect(filterHistory(rows, "income")).toEqual([income]);
  });

  it("soma os custos na compra e desconta na venda", () => {
    expect(tradeTotal({ ...row, fees: "4.99" })).toBe("809.99");
    expect(tradeTotal(sell)).toBe("498.75");
    expect(tradeTotal({ ...row, fees: null })).toBe("805.00");
    expect(tradeTotal(sub)).toBeNull();
    expect(tradeTotal(income)).toBeNull();
  });

  it("soma as taxas só das compras e vendas", () => {
    expect(totalFees(rows)).toBe("6.24");
    expect(totalFees([income])).toBe("0.00");
  });
});

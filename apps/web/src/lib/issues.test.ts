import { describe, expect, it } from "vitest";

import type { PortfolioIssue } from "./api";
import { describeIssue, issueKey, sortIssues } from "./issues";

const base: PortfolioIssue = {
  kind: "cost_pending",
  ticker: "ITSA4",
  other: null,
  trade_id: null,
  trade_date: null,
  price: null,
  currency: null,
  close: null,
  deviation: null,
  income_id: null,
  pay_date: null,
  ex_date: null,
  quantity: null,
  held: null,
};

describe("describeIssue: proventos", () => {
  it("provento por cota que ficou sem cotas na data com", () => {
    const text = describeIssue({
      ...base,
      kind: "income_without_position",
      ticker: "HGLG11",
      income_id: "i1",
      pay_date: "2020-06-15",
      ex_date: "2020-05-29",
      quantity: "10",
      held: "0",
    });
    expect(text.title).toBe("Provento sem cotas na data com");
    expect(text.detail).toBe(
      "HGLG11 pago em 15/06/2020: em 29/05/2020 a carteira não tinha cotas. O valor ficou como estava; confira o lançamento ou exclua o provento.",
    );
  });

  it("extrato que não bate com a carteira", () => {
    const text = describeIssue({
      ...base,
      kind: "income_quantity_mismatch",
      ticker: "ITSA4",
      income_id: "i2",
      pay_date: "2026-09-15",
      quantity: "1000",
      held: "100",
    });
    expect(text.title).toBe("Provento do extrato não bate com a carteira");
    expect(text.detail).toBe(
      "ITSA4 pago em 15/09/2026: o extrato pagou por 1.000 cotas e a carteira tem 100. Falta lançar alguma compra ou venda?",
    );
  });

  it("esconde as quantidades com os valores ocultos", () => {
    const text = describeIssue(
      {
        ...base,
        kind: "income_quantity_mismatch",
        pay_date: "2026-09-15",
        quantity: "1000",
        held: "100",
      },
      true,
    );
    expect(text.detail).not.toContain("1.000");
  });
});

describe("describeIssue", () => {
  it("diz qual código virou qual", () => {
    const text = describeIssue({ ...base, kind: "ticker_change", ticker: "ISAE4", other: "TRPL4" });
    expect(text.title).toBe("Parece que TRPL4 virou ISAE4");
    expect(text.detail).toContain("preço médio de TRPL4 para ISAE4");
  });

  it("mostra o preço lançado, a diferença e o fechamento do dia", () => {
    const text = describeIssue({
      ...base,
      kind: "price_outlier",
      trade_id: "t1",
      trade_date: "2026-02-12",
      price: "100",
      currency: "BRL",
      close: "10.00",
      deviation: "900.00",
    });
    expect(text.detail.replace(/ /g, " ")).toBe(
      "Em 12/02/2026, R$ 100,00 por ação, 900,00% acima do fechamento (R$ 10,00). Use o preço e a quantidade do dia da negociação, sem o ajuste de desdobramentos que vieram depois.",
    );
  });

  it("preço abaixo do fechamento diz abaixo, sem sinal", () => {
    const text = describeIssue({
      ...base,
      kind: "price_outlier",
      trade_date: "2026-02-12",
      price: "1",
      currency: "BRL",
      close: "10.00",
      deviation: "-90.00",
    });
    expect(text.detail).toContain("90,00% abaixo");
  });
});

describe("describeIssue com valores ocultos", () => {
  it("esconde o preço lançado, o fechamento e a diferença exata", () => {
    const text = describeIssue(
      {
        ...base,
        kind: "price_outlier",
        trade_date: "2026-02-12",
        price: "100",
        currency: "BRL",
        close: "10.00",
        deviation: "900.00",
      },
      true,
    );
    expect(text.detail).toBe(
      "Em 12/02/2026, •••• por ação, muito acima do fechamento (••••). Use o preço e a quantidade do dia da negociação, sem o ajuste de desdobramentos que vieram depois.",
    );
  });
});

describe("sortIssues", () => {
  it("troca de código e custo antes do preço fora da curva", () => {
    const sorted = sortIssues([
      { ...base, kind: "price_outlier", ticker: "AAAA3" },
      { ...base, kind: "zero_cost", ticker: "BBBB3" },
      { ...base, kind: "ticker_change", ticker: "CCCC3" },
    ]);
    expect(sorted.map((i) => i.kind)).toEqual(["ticker_change", "zero_cost", "price_outlier"]);
  });
});

describe("valor fora do padrão", () => {
  const huge: PortfolioIssue = {
    ...base,
    kind: "value_outlier",
    ticker: "PETR4",
    trade_date: "2020-03-18",
    price: "26400000",
    currency: "BRL",
    close: "1000.00",
    quantity: "2640000",
  };

  it("mostra a quantidade, o total e o valor comum", () => {
    const { title, detail } = describeIssue(huge);
    expect(title).toBe("Valor muito acima do comum");
    expect(detail.replaceAll("\u00a0", " ")).toBe(
      "Em 18/03/2020, 2.640.000 unidades no total de R$ 26.400.000,00. Os seus lançamentos costumam ficar perto de R$ 1.000,00. Confira se não sobrou zero na quantidade ou no preço.",
    );
  });

  it("oculto, sem números de dinheiro nem de quantidade", () => {
    expect(describeIssue(huge, true).detail).not.toMatch(/2\.640\.000|26\.400|1\.000/);
  });
});

describe("chave de cada aviso", () => {
  it("dois proventos do mesmo ativo não repetem a chave", () => {
    const one = { ...base, kind: "income_quantity_mismatch" as const, income_id: "i1" };
    const two = { ...one, income_id: "i2" };

    expect(issueKey(one)).not.toBe(issueKey(two));
    expect(issueKey({ ...base, trade_id: "t1" })).not.toBe(issueKey({ ...base, trade_id: "t2" }));
  });
});

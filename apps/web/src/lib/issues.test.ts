import { describe, expect, it } from "vitest";

import type { PortfolioIssue } from "./api";
import {
  WITHOUT_EX_DATE,
  changesTotals,
  describeIssue,
  flaggedRows,
  groupByAsset,
  isRightsCode,
  issueKey,
  kindSummary,
  mismatchHint,
  mismatchRuns,
  missingTrade,
  rowComment,
  saleShortage,
  sortIssues,
} from "./issues";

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

describe("changesTotals", () => {
  it("a Visão geral mostra só o que muda os totais", () => {
    const shown = (kind: PortfolioIssue["kind"]) => changesTotals({ ...base, kind });

    expect([shown("sale_shortfall"), shown("value_outlier"), shown("price_outlier")]).toEqual([
      true,
      true,
      true,
    ]);
    expect([shown("cost_pending"), shown("income_without_position")]).toEqual([false, false]);
  });
});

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
      `ITSA4 pago em 15/09/2026: o extrato pagou por 1.000 cotas e a carteira tem 100. Falta lançar alguma compra ou venda? ${WITHOUT_EX_DATE}`,
    );
  });

  it("com a data com, não pede para buscá-la", () => {
    const text = describeIssue({
      ...base,
      kind: "income_quantity_mismatch",
      ticker: "ITSA4",
      income_id: "i2",
      pay_date: "2026-09-15",
      ex_date: "2026-08-20",
      quantity: "1000",
      held: "100",
    });
    expect(text.detail).not.toContain(WITHOUT_EX_DATE);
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
  it("troca de código, venda maior que a posição e custo antes do preço fora da curva", () => {
    const sorted = sortIssues([
      { ...base, kind: "price_outlier", ticker: "AAAA3" },
      { ...base, kind: "zero_cost", ticker: "BBBB3" },
      { ...base, kind: "sale_shortfall", ticker: "DDDD3" },
      { ...base, kind: "ticker_change", ticker: "CCCC3" },
    ]);
    expect(sorted.map((i) => i.kind)).toEqual([
      "ticker_change",
      "sale_shortfall",
      "zero_cost",
      "price_outlier",
    ]);
  });
});

describe("venda maior que a posição", () => {
  const oversold: PortfolioIssue = {
    ...base,
    kind: "sale_shortfall",
    ticker: "QQQQ",
    trade_id: "t1",
    trade_date: "2025-03-14",
    quantity: "7.5",
    held: "5.25",
    currency: "USD",
  };

  it("diz quanto foi vendido, quanto havia e o que falta lançar", () => {
    const { title, detail } = describeIssue(oversold);
    expect(title).toBe("Venda maior que a posição");
    expect(detail).toBe(
      "Em 14/03/2025 a venda foi de 7,5 e a carteira tinha 5,25. Falta uma compra, bonificação ou desdobramento antes dessa data, ou a quantidade da venda está a mais. Até corrigir, o resultado dessa venda fica incompleto.",
    );
    expect(rowComment(oversold)).toContain("5,25");
    expect(kindSummary("sale_shortfall", 1)).toBe("venda maior que a posição");
    expect(kindSummary("sale_shortfall", 2)).toBe("2 vendas maiores que a posição");
  });

  it("esconde as quantidades com os valores ocultos", () => {
    expect(describeIssue(oversold, true).detail).not.toMatch(/7,5|5,25/);
    expect(rowComment(oversold, true)).not.toContain("5,25");
  });

  it("o que falta é a diferença exata, com até 10 casas", () => {
    expect(saleShortage(oversold)).toBe("2.25");
    expect(saleShortage({ ...oversold, quantity: "1.0000000001", held: "1" })).toBe("0.0000000001");
    expect(saleShortage({ ...oversold, quantity: "3", held: "0" })).toBe("3");
  });

  it("destaca a linha da venda no histórico", () => {
    expect(flaggedRows([oversold]).get("t1")).toContain("falta uma compra antes");
  });
});

describe("missingTrade", () => {
  it("carteira com menos que o extrato pede compra; com mais, venda", () => {
    expect(missingTrade("-2.5")).toEqual({ side: "buy", quantity: "2.5" });
    expect(missingTrade("10")).toEqual({ side: "sell", quantity: "10" });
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

const mismatch = (
  pay: string,
  quantity: string,
  held: string,
  ticker = "CXSE3",
): PortfolioIssue => ({
  ...base,
  kind: "income_quantity_mismatch",
  ticker,
  income_id: `i-${ticker}-${pay}`,
  pay_date: pay,
  quantity,
  held,
});

describe("avisos por ativo", () => {
  it("junta os avisos de cada ativo e põe o mais grave primeiro", () => {
    const items = [
      mismatch("2024-01-10", "58", "68"),
      mismatch("2024-02-10", "58", "68"),
      mismatch("2024-03-10", "58", "68"),
      mismatch("2024-01-10", "10", "12", "TAEE4"),
      { ...base, ticker: "ZZZZ3" },
    ];
    const groups = groupByAsset(items);
    expect(groups.map((g) => g.ticker)).toEqual(["ZZZZ3", "CXSE3", "TAEE4"]);
    expect(groups[1].kinds).toEqual([{ kind: "income_quantity_mismatch", count: 3 }]);
    expect(kindSummary("income_quantity_mismatch", 3)).toBe("3 proventos não batem");
    expect(kindSummary("income_quantity_mismatch", 1)).toBe("provento não bate");
  });

  it("transforma os proventos que não batem em trechos com a mesma diferença", () => {
    const runs = mismatchRuns([
      mismatch("2024-03-10", "58", "68"),
      mismatch("2024-01-10", "58", "68"),
      mismatch("2024-02-10", "60", "70"),
      mismatch("2024-06-10", "70", "68"),
      mismatch("2024-07-10", "0.5", "0.25"),
    ]);
    expect(runs.map((r) => [r.first, r.last, r.count, r.difference])).toEqual([
      ["2024-01-10", "2024-03-10", 3, "10"],
      ["2024-06-10", "2024-06-10", 1, "-2"],
      ["2024-07-10", "2024-07-10", 1, "-0.25"],
    ]);
  });

  it("explica o que a diferença sugere", () => {
    expect(mismatchHint("10")).toContain("10 a mais");
    expect(mismatchHint("10")).toContain("venda");
    expect(mismatchHint("-2")).toContain("2 a menos");
    expect(mismatchHint("-2", true)).not.toContain("2 a menos");
  });

  it("reconhece direitos e recibos de subscrição pelo final do código", () => {
    for (const code of ["KNRI13", "HGLG12", "HGLG13", "ABCB1", "ABCB9", "ITSA2", "XPML15"]) {
      expect(isRightsCode(code), code).toBe(true);
    }
    for (const code of ["KNRI11", "ITSA4", "PETR3", "AAPL34", "BOVA11", "IVVB11", "AAPL", ""]) {
      expect(isRightsCode(code), code).toBe(false);
    }
  });

  it("em recibos e direitos, manda reenviar o extrato em vez de lançar compra", () => {
    const missing = mismatchHint("-1", false, true);
    expect(missing).toContain("extrato");
    expect(missing).toContain("Importar");
    expect(missing).not.toContain("falta lançar uma compra");
    expect(mismatchHint("-1", true, true)).not.toContain("1 a menos");
    expect(mismatchHint("2", false, true)).toContain("2 a mais");
    expect(mismatchHint("2", false, true)).not.toContain("falta lançar uma venda");
  });

  it("marca a linha do histórico com o comentário do aviso", () => {
    const rows = flaggedRows([
      { ...mismatch("2024-01-10", "58", "68"), ex_date: "2023-12-20" },
      mismatch("2024-02-10", "58", "68"),
    ]);
    expect(rows.get("i-CXSE3-2024-01-10")).toBe(
      "O extrato pagou por 58; a carteira tinha 68 na data com.",
    );
    expect(rows.get("i-CXSE3-2024-02-10")).toBe(
      `O extrato pagou por 58; a carteira tinha 68 perto do pagamento. ${WITHOUT_EX_DATE}`,
    );
  });
});

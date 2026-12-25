import { describe, expect, it } from "vitest";

import {
  categoryChanges,
  closeReminder,
  monthClose,
  monthSentences,
  uncategorizedShare,
} from "./month-close";

describe("monthClose", () => {
  const base = {
    month: "2026-11",
    today: "2026-12-01",
    contribution: { done: "1200.00", stocks: "1000.00", holdings: "200.00" },
    history: [
      {
        month: "2026-10",
        currency: "BRL" as const,
        bought: "500.00",
        sold: "0.00",
        invested: "9500.00",
      },
      {
        month: "2026-11",
        currency: "BRL" as const,
        bought: "1200.00",
        sold: "200.00",
        invested: "10500.00",
      },
      {
        month: "2026-11",
        currency: "USD" as const,
        bought: "50.00",
        sold: "0.00",
        invested: "50.00",
      },
    ],
    income: [
      { pay_date: "2026-11-14", ticker: "TAEE11", amount: "52.80", currency: "BRL" as const },
      { pay_date: "2026-11-30", ticker: "HGLG11", amount: "22.00", currency: "BRL" as const },
      { pay_date: "2026-10-31", ticker: "HGLG11", amount: "22.00", currency: "BRL" as const },
      { pay_date: "2026-11-20", ticker: "VOO", amount: "1.10", currency: "USD" as const },
    ],
    trend: [
      { month: "2026-11", currency: "BRL" as const, income: "5000.00", expense: "3500.00" },
      { month: "2026-10", currency: "BRL" as const, income: "5000.00", expense: "5200.00" },
    ],
  };

  it("brings the month's contributions, income and leftover in reais", () => {
    const close = monthClose(base);

    expect(close).toEqual({
      bought: "1200.00",
      sold: "200.00",
      contribution: { done: "1200.00", stocks: "1000.00", holdings: "200.00" },
      invested: "10500.00",
      income: "74.80",
      estimated: "0.00",
      partial: false,
      before: { earned: "5000.00", spent: "5200.00", income: "22.00" },
      incomeByTicker: [
        { ticker: "TAEE11", amount: "52.80" },
        { ticker: "HGLG11", amount: "22.00" },
      ],
      earned: "5000.00",
      spent: "3500.00",
      leftover: "1500.00",
      savingsRate: "30.0",
      investedOfLeftover: "80.0",
    });
  });

  it("treats a month with nothing in or out as having no Finanças data", () => {
    const trend = [{ month: "2026-11", currency: "BRL" as const, income: "0.00", expense: "0.00" }];
    const close = monthClose({ ...base, trend });

    expect([close.earned, close.spent, close.leftover]).toEqual([null, null, null]);
  });

  it("leaves the finance part empty without Finanças data for the month", () => {
    const close = monthClose({ ...base, month: "2026-09", trend: [] });

    expect([close.earned, close.leftover, close.savingsRate]).toEqual([null, null, null]);
    expect(close.bought).toBe("0.00");
  });
});

describe("monthClose edges", () => {
  const flows = (bought: string, sold: string) => [
    { month: "2026-11", currency: "BRL" as const, bought, sold, invested: "100.00" },
  ];

  it("leaves out income still to be paid", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-11-20",
      history: flows("0.00", "0.00"),
      contribution: null,
      income: [
        { pay_date: "2026-11-14", ticker: "A", amount: "10.00", currency: "BRL" as const },
        { pay_date: "2026-11-25", ticker: "B", amount: "99.00", currency: "BRL" as const },
      ],
      trend: [],
    });
    expect(close.income).toBe("10.00");
    expect(close.incomeByTicker.map((i) => i.ticker)).toEqual(["A"]);
  });

  it("does not say a share of the leftover became a contribution when more was sold", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: flows("100.00", "300.00"),
      contribution: { done: "-150.00", stocks: "-200.00", holdings: "50.00" },
      income: [],
      trend: [{ month: "2026-11", currency: "BRL" as const, income: "1000.00", expense: "500.00" }],
    });
    expect(close.contribution?.done).toBe("-150.00");
    expect(close.investedOfLeftover).toBeNull();
  });

  it("has a negative leftover and rate when more went out than came in", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: [],
      contribution: null,
      income: [],
      trend: [
        { month: "2026-11", currency: "BRL" as const, income: "1000.00", expense: "1200.00" },
      ],
    });
    expect([close.leftover, close.savingsRate, close.investedOfLeftover]).toEqual([
      "-200.00",
      "-20.0",
      null,
    ]);
  });

  it("has no savings rate without income", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: [],
      contribution: null,
      income: [],
      trend: [{ month: "2026-11", currency: "BRL" as const, income: "0.00", expense: "50.00" }],
    });
    expect(close.savingsRate).toBeNull();
  });
});

describe("monthClose estimates and comparison", () => {
  const paid = (pay_date: string, source: string) => ({
    pay_date,
    ticker: "ITSA4",
    amount: "10.00",
    currency: "BRL" as const,
    source,
  });

  it("says how much of the income is only estimated", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: [],
      contribution: null,
      trend: [],
      income: [paid("2026-11-05", "auto"), paid("2026-11-06", "import")],
    });

    expect(close.estimated).toBe("10.00");
    expect(close.before).toBeNull();
  });

  const running = (today: string) =>
    monthClose({
      month: "2026-12",
      today,
      history: [],
      contribution: { done: "300.00", stocks: "300.00", holdings: "0.00" },
      income: [],
      trend: [
        { month: "2026-11", currency: "BRL", income: "5000.00", expense: "3000.00" },
        { month: "2026-12", currency: "BRL", income: "5000.00", expense: "1000.00" },
      ],
    });

  it("does not compare a month still running nor give it a savings rate", () => {
    const close = running("2026-12-10");

    expect(close.leftover).toBe("4000.00");
    expect(close.before).toBeNull();
    expect(close.savingsRate).toBeNull();
    expect(close.investedOfLeftover).toBeNull();
    expect(monthSentences(close, (value) => value)[0]).toBe(
      "Entrou 5000.00 e saiu 1000.00: sobrou 4000.00.",
    );
  });

  it("still treats the last day of the month as running, and closes it the day after", () => {
    expect(running("2026-12-31").savingsRate).toBeNull();
    expect(running("2027-01-01").savingsRate).toBe("80.0");
    expect(running("2027-01-01").before?.spent).toBe("3000.00");
  });
});

describe("categoryChanges", () => {
  it("orders by the size of the change, counting what appeared or disappeared", () => {
    const changes = categoryChanges(
      [
        { key: "a", label: "Mercado", total: "500.00" },
        { key: "b", label: "Lazer", total: "100.00" },
      ],
      [
        { key: "a", label: "Mercado", total: "450.00" },
        { key: "c", label: "Viagem", total: "900.00" },
      ],
    );

    expect(changes).toEqual([
      { key: "c", label: "Viagem", now: "0.00", before: "900.00", diff: "-900.00" },
      { key: "b", label: "Lazer", now: "100.00", before: "0.00", diff: "100.00" },
      { key: "a", label: "Mercado", now: "500.00", before: "450.00", diff: "50.00" },
    ]);
  });
});

describe("monthSentences", () => {
  const close = {
    bought: "1200.00",
    sold: "200.00",
    contribution: { done: "1000.00", stocks: "800.00", holdings: "200.00" },
    invested: "10500.00",
    income: "50.00",
    estimated: "10.00",
    partial: false,
    before: { earned: "5000.00", spent: "3000.00", income: "40.00" },
    incomeByTicker: [],
    earned: "5000.00",
    spent: "3500.00",
    leftover: "1500.00",
    savingsRate: "30.0",
    investedOfLeftover: "66.7",
  };
  const money = (value: string) => `R$ ${value}`;

  it("conta o mês em frases com o que os números sustentam", () => {
    expect(monthSentences(close, money)).toEqual([
      "Entrou R$ 5000.00 e saiu R$ 3500.00: sobrou R$ 1500.00 (30,0% do que entrou).",
      "Você gastou R$ 500.00 a mais do que no mês anterior.",
      "Você colocou R$ 1000.00 nos investimentos, já descontados vendas e resgates.",
      "Os proventos pagaram R$ 50.00, dos quais R$ 10.00 ainda são estimativa.",
    ]);
  });

  it("diz quando faltou e quando vendeu mais do que comprou", () => {
    const sentences = monthSentences(
      {
        ...close,
        spent: "6000.00",
        leftover: "-1000.00",
        savingsRate: "-20.0",
        before: null,
        contribution: { done: "-300.00", stocks: "-300.00", holdings: "0.00" },
        income: "0.00",
      },
      money,
    );

    expect(sentences).toEqual([
      "Entrou R$ 5000.00 e saiu R$ 6000.00: faltou R$ 1000.00.",
      "Você tirou R$ 300.00 a mais do que colocou nos investimentos.",
    ]);
  });

  it("sem o aporte do mês (ainda carregando) não fala dele", () => {
    const sentences = monthSentences({ ...close, contribution: null }, money);

    expect(sentences.some((s) => s.includes("investimentos"))).toBe(false);
  });

  it("sem a série de Finanças não fala de gasto", () => {
    const sentences = monthSentences(
      { ...close, earned: null, spent: null, leftover: null, savingsRate: null, before: null },
      money,
    );

    expect(sentences.some((s) => s.includes("saiu"))).toBe(false);
  });
});

describe("uncategorizedShare", () => {
  const bar = (key: string, total: string) => ({ key, label: key, total, count: 1, width: 0 });

  it("diz quanto dos gastos ficou sem categoria", () => {
    expect(uncategorizedShare([bar("a", "300.00"), bar("none", "100.00")])).toBe("25.0");
  });

  it("sem gasto sem categoria é zero", () => {
    expect(uncategorizedShare([bar("a", "300.00")])).toBe("0.0");
  });

  it("sem gasto nenhum não há percentual", () => {
    expect(uncategorizedShare([])).toBeNull();
  });
});

describe("closeReminder", () => {
  it("nos 10 primeiros dias lembra de fechar o mês passado", () => {
    expect(closeReminder("2026-12-01")).toBe("2026-11");
    expect(closeReminder("2027-01-10")).toBe("2026-12");
  });

  it("depois do dia 10 não lembra", () => {
    expect(closeReminder("2026-12-11")).toBeNull();
  });
});

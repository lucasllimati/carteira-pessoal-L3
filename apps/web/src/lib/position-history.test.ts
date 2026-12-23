import { describe, expect, it } from "vitest";

import type { AssetHistoryRow } from "./api";
import { defaultPeriod, inPeriod, quantityHistory } from "./position-history";

function row(overrides: Partial<AssetHistoryRow>): AssetHistoryRow {
  return {
    id: "r",
    day: "2026-01-10",
    kind: "buy",
    source: "manual",
    quantity: null,
    held: "0",
    currency: "BRL",
    unit_price: null,
    amount: null,
    fees: null,
    average: null,
    result: null,
    cost_pending: false,
    income_kind: null,
    held_on: null,
    note: null,
    ...overrides,
  };
}

describe("quantityHistory", () => {
  it("sem compra, venda ou evento não há histórico de quantidade", () => {
    expect(quantityHistory([], "2026-05")).toBeNull();
    const onlyIncome = [row({ kind: "income", day: "2026-02-01", held: "50" })];
    expect(quantityHistory(onlyIncome, "2026-05")).toBeNull();
  });

  it("conta mês a mês o que tinha, o que comprou, o que vendeu e com quanto ficou", () => {
    const rows = [
      row({ day: "2026-01-10", kind: "buy", quantity: "100", held: "100" }),
      row({ day: "2026-01-20", kind: "buy", quantity: "50", held: "150" }),
      row({ day: "2026-03-05", kind: "sell", quantity: "150", held: "0" }),
    ];

    const history = quantityHistory(rows, "2026-05");

    expect(history?.months).toEqual([
      {
        month: "2026-01",
        start: "0",
        bought: "150",
        sold: "0",
        events: "0",
        end: "150",
        moved: true,
      },
      {
        month: "2026-02",
        start: "150",
        bought: "0",
        sold: "0",
        events: "0",
        end: "150",
        moved: false,
      },
      {
        month: "2026-03",
        start: "150",
        bought: "0",
        sold: "150",
        events: "0",
        end: "0",
        moved: true,
      },
      { month: "2026-04", start: "0", bought: "0", sold: "0", events: "0", end: "0", moved: false },
      { month: "2026-05", start: "0", bought: "0", sold: "0", events: "0", end: "0", moved: false },
    ]);
    expect(history).toMatchObject({
      current: "0",
      bought: "150",
      sold: "150",
      peak: { quantity: "150", month: "2026-01" },
    });
  });

  it("desdobramento, bonificação, subscrição e grupamento entram em eventos, com sinal", () => {
    const rows = [
      row({ day: "2026-01-10", kind: "buy", quantity: "100", held: "100" }),
      row({ day: "2026-02-10", kind: "split", quantity: "100", held: "200" }),
      row({ day: "2026-02-20", kind: "bonus", quantity: "20", held: "220" }),
      row({ day: "2026-03-10", kind: "reverse_split", quantity: "10", held: "22" }),
      row({ day: "2026-04-10", kind: "subscription", quantity: "8", held: "30" }),
    ];

    const months = quantityHistory(rows, "2026-04")?.months ?? [];

    expect(months.map((m) => [m.month, m.bought, m.events, m.end])).toEqual([
      ["2026-01", "100", "0", "100"],
      ["2026-02", "0", "120", "220"],
      ["2026-03", "0", "-198", "22"],
      ["2026-04", "0", "8", "30"],
    ]);
    expect(quantityHistory(rows, "2026-04")?.bought).toBe("100");
  });

  it("proventos não mexem na quantidade (a posição deles é a da data com)", () => {
    const rows = [
      row({ day: "2026-01-10", kind: "buy", quantity: "100", held: "100" }),
      row({ day: "2026-01-15", kind: "income", held: "999", held_on: "2026-01-12" }),
    ];

    expect(quantityHistory(rows, "2026-01")?.months[0]).toMatchObject({ end: "100", events: "0" });
  });

  it("soma frações sem erro de ponto flutuante", () => {
    const rows = [
      row({ day: "2026-01-10", kind: "buy", quantity: "0.1", held: "0.1" }),
      row({ day: "2026-01-11", kind: "buy", quantity: "0.2", held: "0.3" }),
      row({ day: "2026-02-11", kind: "sell", quantity: "0.0000000001", held: "0.2999999999" }),
    ];

    const history = quantityHistory(rows, "2026-02");

    expect(history?.months[0]).toMatchObject({ bought: "0.3", end: "0.3" });
    expect(history?.months[1]).toMatchObject({ sold: "0.0000000001", end: "0.2999999999" });
  });

  it("ordena por dia, mantendo a ordem da API dentro do mesmo dia", () => {
    const rows = [
      row({ id: "b", day: "2026-02-10", kind: "sell", quantity: "40", held: "60" }),
      row({ id: "a", day: "2026-01-10", kind: "buy", quantity: "100", held: "100" }),
    ];

    const months = quantityHistory(rows, "2026-02")?.months ?? [];

    expect(months.map((m) => m.end)).toEqual(["100", "60"]);
  });

  it("duas linhas do mesmo dia seguem a ordem da API: compra de 100 e depois venda de 40", () => {
    const rows = [
      row({ id: "a", day: "2026-02-10", kind: "buy", quantity: "100", held: "100" }),
      row({ id: "b", day: "2026-02-10", kind: "sell", quantity: "40", held: "60" }),
    ];

    const [february] = quantityHistory(rows, "2026-02")?.months ?? [];

    expect(february).toMatchObject({ bought: "100", sold: "40", end: "60", moved: true });
  });

  it("day trade casado não muda a posição: o mês não conta como movimento", () => {
    const rows = [
      row({ day: "2026-01-10", kind: "buy", quantity: "100", held: "100" }),
      // Compra e venda de 30 no mesmo dia: a posição fica em 100.
      row({ day: "2026-02-10", kind: "buy", quantity: "30", held: "100" }),
      row({ day: "2026-02-10", kind: "sell", quantity: "30", held: "100" }),
    ];

    const history = quantityHistory(rows, "2026-02");

    expect(history?.months[1]).toMatchObject({ bought: "0", sold: "0", end: "100", moved: false });
    expect(history?.bought).toBe("100");
    expect(history?.sold).toBe("0");
  });

  it("evento sem efeito (desdobro antes da primeira compra) não conta como movimento", () => {
    const rows = [
      row({ day: "2026-01-05", kind: "split", quantity: "1", held: "0" }),
      row({ day: "2026-01-10", kind: "buy", quantity: "10", held: "10" }),
    ];

    expect(quantityHistory(rows, "2026-01")?.months[0]).toMatchObject({
      events: "0",
      bought: "10",
      moved: true,
    });
    expect(quantityHistory(rows.slice(0, 1), "2026-01")?.months[0]?.moved).toBe(false);
  });

  it("guarda até 10 casas e descarta o que passa disso", () => {
    const rows = [row({ day: "2026-01-10", kind: "buy", quantity: "1", held: "0.12345678905" })];

    expect(quantityHistory(rows, "2026-01")?.months[0]?.end).toBe("0.123456789");
  });

  it("vai até o mês atual, ou até o último lançamento se ele for mais adiante", () => {
    const rows = [row({ day: "2026-03-10", kind: "buy", quantity: "10", held: "10" })];

    expect(quantityHistory(rows, "2026-05")?.months.at(-1)?.month).toBe("2026-05");
    expect(quantityHistory(rows, "2026-01")?.months.at(-1)?.month).toBe("2026-03");
    expect(quantityHistory(rows, "2026-01")?.current).toBe("10");
  });

  it("atravessa a virada de ano sem pular mês", () => {
    const rows = [row({ day: "2025-11-10", kind: "buy", quantity: "10", held: "10" })];

    const months = quantityHistory(rows, "2026-02")?.months.map((m) => m.month);

    expect(months).toEqual(["2025-11", "2025-12", "2026-01", "2026-02"]);
  });

  it("a maior quantidade é a primeira vez que ela apareceu", () => {
    const rows = [
      row({ day: "2026-01-10", kind: "buy", quantity: "100", held: "100" }),
      row({ day: "2026-02-10", kind: "sell", quantity: "50", held: "50" }),
      row({ day: "2026-03-10", kind: "buy", quantity: "50", held: "100" }),
    ];

    expect(quantityHistory(rows, "2026-03")?.peak).toEqual({ quantity: "100", month: "2026-01" });
  });

  it("o pico conta no meio do mês: comprar e vender tudo no mesmo mês deixa 100, não 0", () => {
    const rows = [
      row({ day: "2026-01-05", kind: "buy", quantity: "100", held: "100" }),
      row({ day: "2026-01-20", kind: "sell", quantity: "100", held: "0" }),
    ];

    const history = quantityHistory(rows, "2026-01");

    expect(history?.peak).toEqual({ quantity: "100", month: "2026-01" });
    expect(history?.months[0]).toMatchObject({ bought: "100", sold: "100", end: "0" });
    expect(history?.current).toBe("0");
  });
});

describe("período", () => {
  const months = Array.from({ length: 80 }, (_, i) => ({
    month: `m${i}`,
    start: "0",
    bought: "0",
    sold: "0",
    events: "0",
    end: "0",
    moved: false,
  }));

  it("escolhe o menor período que cobre todo o histórico", () => {
    expect(defaultPeriod(1)).toBe("12m");
    expect(defaultPeriod(12)).toBe("12m");
    expect(defaultPeriod(13)).toBe("5y");
    expect(defaultPeriod(60)).toBe("5y");
    expect(defaultPeriod(61)).toBe("all");
  });

  it("recorta os últimos meses; Tudo devolve todos", () => {
    expect(inPeriod(months, "12m").map((m) => m.month)).toEqual(
      months.slice(-12).map((m) => m.month),
    );
    expect(inPeriod(months, "5y")).toHaveLength(60);
    expect(inPeriod(months, "all")).toHaveLength(80);
    expect(inPeriod(months.slice(0, 3), "12m")).toHaveLength(3);
  });
});

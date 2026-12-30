import { describe, expect, it } from "vitest";

import type { AssetPriceRanges, PriceWindow } from "./api";
import {
  DEFAULT_PERIOD,
  PERIODS,
  percentFromBase,
  rangeSentence,
  trackLayout,
  unavailableText,
  versusAverage,
  windowOf,
  periodName,
  pointsOf,
} from "./price-range";

function window(days: number, over: Partial<PriceWindow> = {}): PriceWindow {
  return {
    days,
    average: "12.00",
    low: "10.00",
    low_date: "2026-11-03",
    high: "14.00",
    high_date: "2026-12-01",
    sessions: 40,
    change_pct: null,
    unavailable: null,
    ...over,
  };
}

const money = (value: string) => `R$ ${value.replace(".", ",")}`;

describe("períodos", () => {
  it("são 30, 60, 90 e 120 dias, 6 e 12 meses, e 90 dias é o de partida", () => {
    expect([...PERIODS]).toEqual([30, 60, 90, 120, 180, 365]);
    expect(DEFAULT_PERIOD).toBe(90);
  });
});

describe("windowOf", () => {
  const item: AssetPriceRanges = {
    ticker: "ITSA4",
    windows: [window(30), window(90)],
    points: [],
  };

  it("acha a janela pelos dias", () => {
    expect(windowOf(item, 90)?.days).toBe(90);
  });

  it("sem o ativo ou sem a janela, null", () => {
    expect(windowOf(undefined, 90)).toBeNull();
    expect(windowOf(item, 120)).toBeNull();
  });
});

describe("rangeSentence", () => {
  it("diz a média e de quanto a quanto oscilou", () => {
    expect(rangeSentence(window(90), money)).toBe(
      "Últimos 90 dias: média R$ 12,00, de R$ 10,00 a R$ 14,00.",
    );
  });

  it("janela recusada não tem frase de números", () => {
    expect(rangeSentence(window(90, { unavailable: "no_data", average: null }), money)).toBeNull();
  });

  it("sem média ou sem extremos, nada", () => {
    expect(rangeSentence(window(90, { low: null }), money)).toBeNull();
  });
});

describe("unavailableText", () => {
  it("explica cada motivo em português, com os dias", () => {
    expect(unavailableText("no_data", 60)).toBe("Sem fechamentos nos últimos 60 dias.");
    expect(unavailableText("short_history", 120)).toBe(
      "O histórico guardado é mais curto que 120 dias.",
    );
    expect(unavailableText("possible_split", 30)).toContain("30% ou mais de um dia para o outro");
    expect(unavailableText("possible_split", 30)).toContain("desdobramento");
  });
});

describe("percentFromBase", () => {
  it("variação exata sobre a base, com 2 casas", () => {
    expect(percentFromBase("9.70", "10.00")).toBe("-3.00");
    expect(percentFromBase("10.30", "10.00")).toBe("3.00");
    expect(percentFromBase("10.00", "10.00")).toBe("0.00");
  });

  it("aceita preços com mais de 2 casas, sem float", () => {
    expect(percentFromBase("0.0987", "0.1000")).toBe("-1.30");
    expect(percentFromBase("1.005", "1.000")).toBe("0.50");
  });

  it("arredonda meio para cima em valor absoluto (simétrico)", () => {
    expect(percentFromBase("10.0005", "10.0000")).toBe("0.01");
    expect(percentFromBase("9.9995", "10.0000")).toBe("-0.01");
  });

  it("base zero, negativa ou texto inválido: null", () => {
    expect(percentFromBase("10", "0")).toBeNull();
    expect(percentFromBase("10", "-5")).toBeNull();
    expect(percentFromBase("abc", "10")).toBeNull();
    expect(percentFromBase("10", "")).toBeNull();
  });

  it("valores enormes continuam exatos", () => {
    expect(percentFromBase("90071992547409.93", "90071992547409.93")).toBe("0.00");
  });
});

describe("versusAverage", () => {
  it("abaixo, acima ou igual à média do período, com a variação", () => {
    expect(versusAverage("11.40", window(90))).toBe("5,00% abaixo da média dos últimos 90 dias");
    expect(versusAverage("12.60", window(90))).toBe("5,00% acima da média dos últimos 90 dias");
    expect(versusAverage("12.00", window(90))).toBe("na média dos últimos 90 dias");
  });

  it("sem média, null", () => {
    expect(
      versusAverage("11.40", window(90, { average: null, unavailable: "no_data" })),
    ).toBeNull();
  });
});

describe("trackLayout", () => {
  const base = { price: "12.00", low: "10.00", high: "14.00", average: "12.00" };

  it("põe a faixa, a média e a cotação numa escala 0–100 com folga nas pontas", () => {
    const layout = trackLayout({ ...base, cost: null, ceiling: null });
    expect(layout.band.left).toBeGreaterThan(0);
    expect(layout.band.left + layout.band.width).toBeLessThan(100);
    expect(layout.price).toBeCloseTo(50, 5);
    expect(layout.average).toBeCloseTo(50, 5);
    // Cotação e média diferentes: cada marcador fica no seu lugar (não trocados).
    const apart = trackLayout({
      ...base,
      price: "11.00",
      average: "13.00",
      cost: null,
      ceiling: null,
    });
    expect(apart.price).toBeLessThan(apart.average);
    expect(apart.price).toBeGreaterThan(apart.band.left);
    expect(apart.average).toBeLessThan(apart.band.left + apart.band.width);
    expect(layout.cost).toBeNull();
    expect(layout.ceiling).toBeNull();
  });

  it("o preço médio e o teto estendem a escala quando caem fora da faixa", () => {
    const layout = trackLayout({ ...base, cost: "8.00", ceiling: "16.00" });
    expect(layout.cost).toBeLessThan(layout.band.left);
    expect(layout.ceiling).toBeGreaterThan(layout.band.left + layout.band.width);
    expect(layout.cost).toBeGreaterThanOrEqual(0);
    expect(layout.ceiling).toBeLessThanOrEqual(100);
  });

  it("cotação fora da faixa também cabe", () => {
    const layout = trackLayout({ ...base, price: "20.00", cost: null, ceiling: null });
    expect(layout.price).toBeGreaterThan(layout.band.left + layout.band.width);
    expect(layout.price).toBeLessThanOrEqual(100);
  });

  it("tudo igual: centraliza em vez de dividir por zero", () => {
    const layout = trackLayout({
      price: "5",
      low: "5",
      high: "5",
      average: "5",
      cost: "5",
      ceiling: "5",
    });
    expect(layout.price).toBe(50);
    expect(layout.band.width).toBeGreaterThanOrEqual(0);
    expect(Number.isFinite(layout.band.left)).toBe(true);
  });
});

describe("pointsOf", () => {
  const points = [
    { date: "2026-01-05", close: "8.00" },
    { date: "2026-07-10", close: "9.00" },
    { date: "2026-12-20", close: "10.00" },
  ];

  it("corta os fechamentos no período escolhido", () => {
    const item = { ticker: "ITSA4", windows: [window(30), window(180), window(365)], points };
    const closes = (days: number) => pointsOf(item, days, "2026-12-30").map((p) => p.close);
    expect(closes(30)).toEqual(["10.00"]);
    expect(closes(180)).toEqual(["9.00", "10.00"]);
    expect(closes(365)).toEqual(["8.00", "9.00", "10.00"]);
  });

  it("com um possível desdobramento no período, sem linha", () => {
    const item = { ticker: "X", windows: [window(365, { unavailable: "possible_split" })], points };
    expect(pointsOf(item, 365, "2026-12-30")).toEqual([]);
  });

  it("6 e 12 meses pelo nome", () => {
    expect([90, 180, 365].map(periodName)).toEqual(["90 dias", "6 meses", "12 meses"]);
  });
});

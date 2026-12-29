import { describe, expect, it } from "vitest";

import { behindCdi, riskStats, underwater } from "./risk";

const point = (date: string, portfolio: string, drawdown: string) => ({
  date,
  portfolio,
  drawdown,
});

describe("riskStats", () => {
  const points = [
    point("2025-01-02", "100", "0"),
    point("2025-02-03", "110", "0"),
    point("2025-03-03", "88", "-20"),
    point("2025-04-01", "99", "-10"),
    point("2025-05-02", "111", "0"),
    point("2025-06-02", "105", "-5.4054"),
  ];

  it("diz quanto está abaixo do pico agora", () => {
    expect(riskStats(points, [])?.current).toBe("-5.41");
  });

  it("acha a maior queda, do pico ao fundo, e quando voltou ao pico", () => {
    expect(riskStats(points, [])?.worst).toEqual({
      pct: "-20.00",
      peak: "2025-02-03",
      trough: "2025-03-03",
      recovered: "2025-05-02",
      days: 88,
    });
  });

  it("queda que ainda não voltou ao pico fica sem data de recuperação", () => {
    const falling = [point("2025-01-02", "100", "0"), point("2025-02-03", "80", "-20")];

    expect(riskStats(falling, [])?.worst).toMatchObject({ recovered: null, days: null });
  });

  it("o pior período de 12 meses seguidos, compondo os meses", () => {
    // Jan/2025 cai 10%, os 11 meses seguintes ficam parados e jan/2026 sobe 5%.
    const months = [
      ...Array.from({ length: 12 }, (_, i) => ({
        month: `2025-${String(i + 1).padStart(2, "0")}`,
        portfolio: i === 0 ? "-10" : "0",
      })),
      { month: "2026-01", portfolio: "5" },
    ];

    expect(riskStats(points, months)?.worst12).toEqual({
      pct: "-10.00",
      from: "2025-01",
      to: "2025-12",
    });
  });

  it("com menos de 12 meses não há pior 12 meses", () => {
    expect(riskStats(points, [{ month: "2025-01", portfolio: "1" }])?.worst12).toBeNull();
  });

  it("avisa quando o histórico tem menos de 12 meses", () => {
    const year = Array.from({ length: 12 }, (_, i) => ({
      month: `2025-${String(i + 1).padStart(2, "0")}`,
      portfolio: "1",
    }));
    expect(riskStats(points, year.slice(0, 11))?.shortHistory).toBe(true);
    expect(riskStats(points, year)?.shortHistory).toBe(false);
  });

  it("sem pontos não há nada", () => {
    expect(riskStats([], [])).toBeNull();
  });
});

describe("abaixo do pico", () => {
  it("mede cada dia contra o maior valor até ali e pula o dia sem dado", () => {
    expect(underwater(["100", "120", null, "90", "132"])).toEqual([0, 0, null, -25, 0]);
  });
});

describe("contra o CDI", () => {
  it("conta do melhor momento contra o CDI, mesmo com a carteira subindo", () => {
    const point = (date: string, portfolio: string, cdi: string | null) => ({
      date,
      portfolio,
      cdi,
    });
    const points = [
      point("2026-01-02", "100", "100"),
      point("2026-02-02", "110", "100"),
      point("2026-03-02", "112", "112"),
      point("2026-03-03", "113", null),
    ];
    expect(behindCdi(points)).toEqual({ pct: "-9.09", since: "2026-02-02" });
    expect(behindCdi([point("2026-01-02", "100", null)])).toBeNull();
  });
});

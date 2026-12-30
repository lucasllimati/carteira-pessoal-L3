import { expect, it } from "vitest";

import type { AssetClass } from "./api";
import { classMonths, gainRows, monthsOf, monthStats, monthTotals } from "./monthly-gains";

const row = (
  ticker: string,
  asset_class: AssetClass,
  [start, money_in, income, end, gain]: string[],
) => ({ ticker, asset_class, start, money_in, income, end, gain });

const MONTHS = [
  {
    month: "2026-10",
    assets: [
      row("ITSA4", "acoes", ["0.00", "1000.00", "0.00", "1100.00", "100.00"]),
      row("MXRF11", "fiis", ["500.00", "0.00", "5.00", "480.00", "-15.00"]),
    ],
  },
  {
    month: "2026-11",
    assets: [
      row("ITSA4", "acoes", ["1100.00", "-200.00", "10.00", "850.00", "-40.00"]),
      row("MXRF11", "fiis", ["480.00", "0.00", "5.00", "480.00", "5.00"]),
    ],
  },
  { month: "2026-12", assets: [] },
];

it("soma cada mês e diz o melhor, o pior e quantos foram para cada lado", () => {
  const totals = monthTotals(MONTHS);
  expect(totals.map((t) => [t.gain, t.income])).toEqual([
    ["85.00", "5.00"],
    ["-35.00", "15.00"],
    ["0.00", "0.00"],
  ]);
  const stats = monthStats(totals);
  expect([stats?.best.month, stats?.worst.month]).toEqual(["2026-10", "2026-11"]);
  expect([stats?.positive, stats?.negative, stats?.neutral]).toEqual([1, 1, 1]);
  expect(monthStats([])).toBeNull();
});

it("junta os meses por ativo: o começo do primeiro, o fim do último e o % sobre o que entrou", () => {
  const [itsa, mxrf] = gainRows(MONTHS.slice(0, 2), "asset");
  expect(itsa).toMatchObject({
    name: "ITSA4",
    start: "0.00",
    end: "850.00",
    moneyIn: "800.00",
    income: "10.00",
    gain: "60.00",
  });
  // 60 sobre os 1.000 que entraram: a retirada de 200 não diminui a base.
  expect(Number(itsa.pct)).toBe(6);
  expect([mxrf.name, mxrf.gain]).toEqual(["MXRF11", "-10.00"]);
});

it("por tipo, usa o nome da classe; com uma classe só, tira as outras", () => {
  expect(gainRows(MONTHS, "class").map((r) => [r.name, r.gain])).toEqual([
    ["Ações", "60.00"],
    ["FIIs", "-10.00"],
  ]);
  expect(monthTotals(monthsOf(MONTHS, "fiis")).map((t) => t.gain)).toEqual([
    "-15.00",
    "5.00",
    "0.00",
  ]);
  expect(classMonths(MONTHS).map((c) => c.gains)).toEqual([
    ["100.00", "-40.00", "0.00"],
    ["-15.00", "5.00", "0.00"],
  ]);
});

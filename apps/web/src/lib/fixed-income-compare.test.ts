import { describe, expect, it } from "vitest";

import type { FixedIncomeOutcome } from "./api";
import {
  addMonths,
  against,
  compareInput,
  curveDays,
  leaderOf,
  leadership,
  rankOptions,
  START_ROWS,
} from "./fixed-income-compare";

const TODAY = "2026-12-25";
const fields = { amount: "10.000,00", until: "2028-12-25", rows: START_ROWS };

describe("compareInput", () => {
  it("manda a letra pela lei nova e o resto pela tabela regressiva", () => {
    expect(compareInput(fields, TODAY)).toEqual({
      amount: "10000.00",
      until: "2028-12-25",
      options: [
        { indexer: { kind: "cdi", rate: "100" }, tax_regime: "regressive" },
        { indexer: { kind: "cdi", rate: "90" }, tax_regime: "flat" },
        { indexer: { kind: "selic", rate: "0.1" }, tax_regime: "regressive" },
      ],
    });
  });

  it("diz qual campo está errado", () => {
    expect(compareInput({ ...fields, amount: "0" }, TODAY)).toMatch(/valor a aplicar/);
    expect(compareInput({ ...fields, until: TODAY }, TODAY)).toMatch(/depois de hoje/);
    expect(compareInput({ ...fields, until: "" }, TODAY)).toMatch(/depois de hoje/);
    const rows = [START_ROWS[0], { ...START_ROWS[1], rate: "" }];
    expect(compareInput({ ...fields, rows }, TODAY)).toMatch(/^Opção 2: /);
  });
});

describe("addMonths", () => {
  it("fica no último dia do mês mais curto", () => {
    expect(addMonths("2026-08-31", 6)).toBe("2027-02-28");
    expect(addMonths("2026-12-25", 24)).toBe("2028-12-25");
  });
});

describe("rankOptions", () => {
  const outcome = (net: string) => ({ net }) as FixedIncomeOutcome;
  const input = compareInput(fields, TODAY);
  if (typeof input === "string") throw new Error(input);

  it("põe o maior líquido primeiro e o que faltou no fim", () => {
    const ranked = rankOptions(START_ROWS, input, {
      today: TODAY,
      premises: null,
      results: [null, outcome("12000.00"), outcome("12000.01")],
      curve: [],
    });

    expect(ranked.map((o) => [o.title, o.best])).toEqual([
      ["Tesouro · Selic + 0,1% ao ano", true],
      ["LCI/LCA · 90% do CDI", false],
      ["CDB · 100% do CDI", false],
    ]);
  });

  it("não elege vencedor quando só uma opção foi calculada", () => {
    const ranked = rankOptions(START_ROWS, input, {
      today: TODAY,
      premises: null,
      results: [outcome("12000.00"), null, null],
      curve: [],
    });

    expect(ranked.some((o) => o.best)).toBe(false);
  });
});

describe("as outras datas de resgate", () => {
  it("vai até a data escolhida, com os degraus do imposto e os prazos da tabela", () => {
    const days = curveDays(TODAY, "2028-12-25");

    expect(days).toEqual([...new Set(days)].sort());
    expect(days.length).toBeLessThanOrEqual(40);
    expect(days[0] > TODAY).toBe(true);
    // 180 e 181 dias; o fim; 5 anos, que passa dele e só serve à tabela.
    for (const day of ["2027-06-23", "2027-06-24", "2028-12-25", "2031-12-25"])
      expect(days).toContain(day);
  });

  it("com um dia de prazo, não pede hoje nem o passado", () => {
    expect(curveDays(TODAY, "2026-12-26").every((day) => day > TODAY)).toBe(true);
  });

  it("mede contra a opção de referência", () => {
    expect(against(["100.00", "98.50", null], 0)).toEqual(["0.00", "-1.50", null]);
    expect(against([null, "98.50"], 0)).toEqual([null, null]);
  });

  it("diz quem está na frente em cada trecho; no empate, quem já estava continua", () => {
    expect(leaderOf([null, null])).toBeNull();
    expect(leaderOf(["1.00", "2.00", "2.00"])).toBe(1);
    const point = (until: string, ...nets: (string | null)[]) => ({ until, nets });
    expect(
      leadership([
        point("2027-01-01", "1.00", "2.00"),
        point("2027-02-01", "3.00", "3.00"),
        point("2027-03-01", "5.00", "4.00"),
        point("2027-04-01", null, null),
      ]),
    ).toEqual([
      { leader: 1, from: "2027-01-01", until: "2027-02-01" },
      { leader: 0, from: "2027-03-01", until: "2027-03-01" },
    ]);
  });
});

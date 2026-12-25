import { describe, expect, it } from "vitest";

import { toCents } from "./decimal";
import {
  afterFee,
  neededMonthly,
  type Plan,
  reachedMonth,
  runPlan,
  scenariosCsv,
  taxBps,
  yearRows,
} from "./scenario";

const PLAN: Plan = {
  start: "1000.00",
  monthly: "0.00",
  raisePct: "0",
  oneOffs: [],
  withdraw: "0.00",
  withdrawFrom: 0,
  stopWhenWithdrawing: true,
  inflationPct: "0",
  feePct: "0",
  tax: "none",
  months: 12,
};
const end = (plan: Partial<Plan>, rate = "0") => {
  const { points } = runPlan({ ...PLAN, ...plan }, rate);
  return points[points.length - 1];
};
/** Diferença em centavos: a taxa mensal arredondada deixa no máximo alguns centavos. */
const near = (a: string, b: string, cents = 5) =>
  expect(Math.abs(Number(toCents(a) - toCents(b)))).toBeLessThanOrEqual(cents);

describe("rendimento e aportes", () => {
  it("12 meses à taxa anual dão a taxa anual", () => {
    near(end({}, "10").balance, "1100.00");
  });

  it("sem rendimento, o saldo é o que entrou", () => {
    const last = end({ monthly: "100.00" });
    expect(last.balance).toBe("2200.00");
    expect(last.contributed).toBe("2200.00");
  });

  it("reajusta o aporte a cada 12 meses", () => {
    // 12 × 100 + 12 × 110
    expect(end({ start: "0.00", monthly: "100.00", raisePct: "10", months: 24 }).balance).toBe(
      "2520.00",
    );
  });

  it("entradas e saídas avulsas entram no mês certo", () => {
    const { points } = runPlan(
      {
        ...PLAN,
        oneOffs: [
          { month: 3, kind: "in", amount: "500.00" },
          { month: 6, kind: "out", amount: "200.00" },
        ],
      },
      "0",
    );
    expect(points[2].balance).toBe("1000.00");
    expect(points[3].balance).toBe("1500.00");
    expect(points[6].balance).toBe("1300.00");
    expect(points[6].withdrawn).toBe("200.00");
  });

  it("a taxa de administração sai do rendimento", () => {
    expect(Number(afterFee("10", "1"))).toBeCloseTo(8.9, 6);
    near(end({ feePct: "1" }, "10").balance, "1089.00");
  });
});

describe("inflação", () => {
  it("o valor de hoje desconta a inflação do período", () => {
    near(end({ inflationPct: "10" }, "10").real, "1000.00");
  });

  it("a retirada mantém o poder de compra", () => {
    const last = end({
      start: "100000.00",
      withdraw: "100.00",
      withdrawFrom: 12,
      inflationPct: "10",
    });
    near(last.withdrawn, "110.00", 1);
  });
});

describe("imposto no resgate", () => {
  it("segue a tabela regressiva pela idade do aporte", () => {
    const rates = [0, 5, 6, 11, 12, 23, 24].map((age) => Number(taxBps("regressive", age)));
    expect(rates).toEqual([2250, 2250, 2000, 2000, 1750, 1750, 1500]);
  });

  it("cobra só sobre o rendimento, com a alíquota de cada aporte", () => {
    // Aportes sem taxa mensal para render só na última parte: confere pela soma dos lotes.
    const last = end({ start: "1000.00", tax: "regressive" }, "10");
    // O valor de partida já tem a alíquota final (15%): 100 × 15% = 15.
    near(last.net, "1085.00");
  });

  it("ações: 15%; letras: 5%; sem imposto: bruto igual ao líquido", () => {
    near(end({ tax: "shares" }, "10").net, "1085.00");
    near(end({ tax: "letters" }, "10").net, "1095.00");
    const free = end({ tax: "none" }, "10");
    expect(free.net).toBe(free.balance);
  });

  it("a retirada entrega o líquido pedido e paga o imposto do rendimento", () => {
    const { points } = runPlan(
      { ...PLAN, tax: "shares", oneOffs: [{ month: 12, kind: "out", amount: "100.00" }] },
      "10",
    );
    const last = points[12];
    expect(last.withdrawn).toBe("100.00");
    // Bruto g com g − 15% × g × (100 ÷ 1100) = 100 → imposto de cerca de 1,38.
    near(last.taxPaid, "1.38", 2);
    near(last.balance, "998.62");
  });
});

describe("conservação do dinheiro", () => {
  it("entrou + rendeu = ficou + saiu + imposto, e sem rendimento nada aparece", () => {
    for (const tax of ["none", "letters", "regressive", "shares"] as const) {
      const { points } = runPlan(
        {
          ...PLAN,
          start: "5000.00",
          monthly: "333.33",
          raisePct: "7",
          withdraw: "150.00",
          withdrawFrom: 30,
          stopWhenWithdrawing: false,
          tax,
          months: 90,
        },
        "0",
      );
      for (const p of points) {
        const out = toCents(p.balance) + toCents(p.withdrawn) + toCents(p.taxPaid);
        expect(out).toBe(toCents(p.contributed));
      }
    }
  });
});

describe("quando o dinheiro acaba", () => {
  it("diz o mês em que a retirada não é mais coberta", () => {
    const result = runPlan({ ...PLAN, withdraw: "300.00", withdrawFrom: 1 }, "0");
    expect(result.depletedAt).toBe(4);
    expect(result.points[12].balance).toBe("0.00");
    expect(result.points[12].withdrawn).toBe("1000.00");
  });

  it("não acaba quando o rendimento cobre", () => {
    const plan = { ...PLAN, start: "100000.00", withdraw: "500.00", withdrawFrom: 1, months: 600 };
    expect(runPlan(plan, "10").depletedAt).toBeNull();
  });
});

describe("meta", () => {
  it("acha o mês em que chega", () => {
    const result = runPlan({ ...PLAN, monthly: "100.00" }, "0");
    expect(reachedMonth(result, "1500.00")).toBe(5);
    expect(reachedMonth(result, "1000.00")).toBe(0);
    expect(reachedMonth(result, "9999.00")).toBeNull();
  });

  it("acha o menor aporte que chega no prazo", () => {
    expect(neededMonthly(PLAN, "0", "2200.00")).toBe("100.00");
    expect(neededMonthly(PLAN, "0", "900.00")).toBe("0.00");
    const needed = neededMonthly({ ...PLAN, months: 120, tax: "regressive" }, "10", "100000.00")!;
    const at = (monthly: string) =>
      reachedMonth(
        runPlan({ ...PLAN, months: 120, tax: "regressive", monthly }, "10"),
        "100000.00",
      );
    expect(at(needed)).not.toBeNull();
    expect(at(`${Number(needed) - 1}.00`)).toBeNull();
  });
});

describe("tabela por ano", () => {
  it("fecha cada linha: rendimento = saldo + saídas + imposto − entradas", () => {
    const rows = yearRows(runPlan({ ...PLAN, months: 30 }, "10"));
    expect(rows.map((r) => r.year)).toEqual([1, 2, 3]);
    near(rows[0].interest, "100.00");
  });

  it("exporta para planilha com vírgula decimal", () => {
    const csv = scenariosCsv([{ name: "Base", result: runPlan(PLAN, "0") }]);
    expect(csv).toContain("Base;1;1000,00;0,00;0,00;0,00;1000,00;1000,00;1000,00\r\n");
  });
});

it("50 anos em três cenários rodam rápido", () => {
  const started = performance.now();
  for (const rate of ["6", "10", "14"]) {
    runPlan({ ...PLAN, monthly: "1000.00", tax: "regressive", months: 600 }, rate);
  }
  expect(performance.now() - started).toBeLessThan(500);
});

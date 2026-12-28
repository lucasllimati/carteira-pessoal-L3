import { describe, expect, it } from "vitest";

import type { AnnualReport } from "./annual-report";
import type { Holding, TradeItem } from "./api";
import type { MonthClose } from "./month-close";
import {
  ANNUAL_COLUMNS,
  annualLines,
  CLOSE_COLUMNS,
  closeLines,
  HOLDING_COLUMNS,
  TRADE_COLUMNS,
} from "./screen-tables";
import { tableCsv } from "./table-csv";

const REPORT = {
  year: 2025,
  partial: false,
  start: null,
  end: { date: "2025-12-30", market: "1100.00", invested: "1000.00" },
  newMoney: "1000.00",
  result: "100.00",
  gain: "110.00",
  bought: "1000.00",
  sold: "0.00",
  returns: null,
  income: "10.00",
  incomeBefore: null,
  incomeByMonth: null,
  incomeByTicker: [{ ticker: "ITSA4", amount: "10.00" }],
  darf: "45.00",
  darfPaid: "0.00",
  darfMonths: 1,
  darfUncertain: false,
} satisfies AnnualReport;

const CLOSE = {
  bought: "500.00",
  sold: "0.00",
  contribution: { done: "700.00", stocks: "500.00", holdings: "200.00" },
  invested: "1000.00",
  income: "12.50",
  estimated: "2.50",
  partial: false,
  before: null,
  incomeByTicker: [{ ticker: "ITSA4", amount: "12.50" }],
  earned: "5000.00",
  spent: "3000.00",
  leftover: "2000.00",
  savingsRate: "40.0",
  investedOfLeftover: "35.0",
} satisfies MonthClose;

describe("planilhas das telas", () => {
  it("fechamento: investimentos, proventos por ativo e todas as categorias", () => {
    const sheet = tableCsv(
      CLOSE_COLUMNS,
      closeLines(CLOSE, [
        { label: "Mercado", total: "2900.00" },
        { label: "Sem categoria", total: "100.00" },
      ]),
    );
    expect(sheet).toContain("Investimentos;Aporte do mês;700,00");
    expect(sheet).toContain("Proventos;Dos quais estimados;2,50");
    expect(sheet).toContain("Proventos;ITSA4;12,50");
    expect(sheet).toContain("Dia a dia;Sobrou;2000,00");
    expect(sheet).toContain("Dia a dia;Taxa de poupança (%);40,0");
    expect(sheet).toContain("Gastos;Mercado;2900,00");
    expect(sheet).toContain("Gastos;Sem categoria;100,00");
  });

  it("fechamento sem Finanças não põe linhas do dia a dia nem gastos", () => {
    const sheet = tableCsv(
      CLOSE_COLUMNS,
      closeLines({ ...CLOSE, earned: null, spent: null, leftover: null, savingsRate: null }, []),
    );
    expect(sheet).toContain("Investimentos;Compras na bolsa;500,00");
    expect(sheet).not.toContain("Dia a dia");
    expect(sheet).not.toContain("Gastos");
  });

  it("relatório anual: totais, proventos por ativo e o DARF só com a carteira inteira", () => {
    const whole = tableCsv(ANNUAL_COLUMNS, annualLines(REPORT, false));
    expect(whole).toContain("Valor no fim do ano;1100,00");
    expect(whole).toContain("Rentabilidade (%);\r\n");
    expect(whole).toContain("Proventos de ITSA4;10,00");
    expect(whole).toContain("DARF do ano;45,00");
    expect(tableCsv(ANNUAL_COLUMNS, annualLines(REPORT, true))).not.toContain("DARF");
  });

  it("renda fixa com histórico incompleto não inventa rendimento", () => {
    const holding = {
      name: "CDB",
      asset_class: "renda_fixa",
      yield_amount: "99.00",
      yield_pct: "9.00",
      incomplete: true,
    } as Holding;
    expect(tableCsv(HOLDING_COLUMNS, [holding])).not.toContain("99,00");
  });

  it("compras e vendas em português", () => {
    const trade = { trade_date: "2026-01-05", side: "sell", ticker: "ITSA4", source: "import" };
    const line = tableCsv(TRADE_COLUMNS, [trade as TradeItem]).split("\r\n")[1];
    expect(line).toMatch(/^05\/01\/2026;Venda;ITSA4;.*;Importado$/);
  });
});

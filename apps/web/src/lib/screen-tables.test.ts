import { describe, expect, it } from "vitest";

import type { AnnualReport } from "./annual-report";
import type { Holding, TradeItem } from "./api";
import { ANNUAL_COLUMNS, annualLines, HOLDING_COLUMNS, TRADE_COLUMNS } from "./screen-tables";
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

describe("planilhas das telas", () => {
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

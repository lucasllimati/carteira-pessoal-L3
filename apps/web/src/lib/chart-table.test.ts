import { describe, expect, it } from "vitest";

import { fileSlug, footerValues, moneyOf, sheetColumns } from "./chart-table";
import { formatMoney } from "./format";
import { tableCsv } from "./table-csv";

const rows = [
  { title: "Jan", cells: [formatMoney("1234.50", "BRL"), "—", "12%"] },
  { title: "Fev", cells: [formatMoney("-34.5", "BRL"), formatMoney("10", "BRL"), "3%"] },
];

describe("tabela do gráfico", () => {
  it("volta do texto formatado ao decimal exato", () => {
    for (const value of ["0.00", "1234567.89", "-0.10", "999.99"])
      for (const currency of ["BRL", "USD"] as const)
        expect(moneyOf(formatMoney(value, currency))).toBe(value);
    expect(moneyOf("R$ 10,00 (lançado R$ 5,00)")).toBe("10.00");
    for (const text of ["—", "não definido", "12%", "R$ 1,2 mil", "••••"])
      expect(moneyOf(text)).toBeNull();
  });

  it("soma e divide só as colunas pedidas", () => {
    expect(footerValues(rows, [0, 1], false)).toEqual(["1200.00", "10.00", null]);
    expect(footerValues(rows, [0], true)).toEqual(["600.00", null, null]);
    expect(footerValues([], [0], true)).toEqual([]);
  });

  it("o arquivo leva número no dinheiro e texto no resto", () => {
    const csv = tableCsv(sheetColumns("Mês", ["Pago", "Outro", "Parte"], rows), rows);
    expect(csv.split("\r\n").slice(0, 3)).toEqual([
      "\ufeffMês;Pago (R$);Outro (R$);Parte",
      "Jan;1234,50;—;12%",
      "Fev;-34,50;10,00;3%",
    ]);
  });

  it("dá nome ao arquivo sem acento", () => {
    expect(fileSlug("Compras e vendas por mês, em reais")).toBe("compras-e-vendas-por-mes");
  });
});

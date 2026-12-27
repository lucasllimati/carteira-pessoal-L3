import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { BankInvestments } from "@/lib/api";

import { InvestmentsResult } from "./investments-check";

const data: BankInvestments = {
  same: 2,
  different: [{ code: "HGLG11", name: "CSHG LOG", bank_quantity: "12", app_quantity: "10" }],
  uncompared: [{ name: "CDB BANCO X", balance: "2000.00", currency: "BRL" }],
};
const html = (value: BankInvestments, hidden = false) =>
  renderToStaticMarkup(<InvestmentsResult data={value} hidden={hidden} />);

describe("InvestmentsResult", () => {
  it("lista só o que difere e o que é para olhar", () => {
    const text = html(data);
    expect(text).toContain("1 ativo difere de 3");
    expect(text).toContain("banco 12 · app 10");
    expect(text).toContain("CDB BANCO X");
  });

  it("tudo igual e nada para mostrar", () => {
    expect(html({ same: 2, different: [], uncompared: [] })).toContain("2 ativos conferem");
    expect(html({ same: 0, different: [], uncompared: [] })).toContain("nenhum investimento");
  });

  it("escondido, não mostra quantidades nem saldos", () => {
    const text = html(data, true);
    expect(text).not.toContain("banco 12");
    expect(text).not.toContain("2.000,00");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IncomeEventItem } from "@/lib/api";
import type { IncomeMatch } from "@/lib/find-income";

import { FoundIncome } from "./find-income-card";

const EVENT: IncomeEventItem = {
  id: "1",
  pay_date: "2026-03-02",
  ex_date: null,
  ticker: "ITSA4",
  kind: "dividendo",
  amount: "50.00",
  quantity: "100",
  currency: "BRL",
  source: "auto",
  gross_amount: null,
  per_share: null,
  per_unit: null,
  reimbursement: false,
  import_file_name: null,
  created_at: "2026-03-02T00:00:00Z",
  edited_at: null,
};
const text = (matches: IncomeMatch[]) =>
  renderToStaticMarkup(
    <FoundIncome matches={matches} hidden={false} onRecord={() => {}} onSearch={() => {}} />,
  ).replaceAll("\u00a0", " ");

describe("FoundIncome", () => {
  it("diz o ativo e oferece lançar o estimado como reembolso", () => {
    const html = text([{ event: EVENT, kind: "net", days: 0, shares: null }]);
    expect(html).toContain("ITSA4");
    expect(html).toContain("no mesmo dia (estimado)");
    expect(html).toContain("Lançar como reembolso de ITSA4");
  });

  it("na parte alugada, pede as duas partes em vez de um botão que apagaria o resto", () => {
    const html = text([{ event: EVENT, kind: "part", days: 1, shares: 60 }]);
    expect(html).toContain("Equivale a 60 das suas 100");
    expect(html).toContain("registre as duas partes");
    expect(html).not.toContain("<button");
  });

  it("sem achado, diz o que tentar", () => {
    expect(text([])).toContain("Buscar proventos");
    expect(
      text([{ event: { ...EVENT, source: "import" }, kind: "net", days: 0, shares: null }]),
    ).toContain("já lançado");
  });
});

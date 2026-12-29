import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IncomeEventItem } from "@/lib/api";

import { IncomeForm } from "./income-form";

const imported: IncomeEventItem = {
  id: "p1",
  pay_date: "2024-11-27",
  ex_date: null,
  ticker: "TAEE4",
  kind: "jcp",
  amount: "4.86",
  quantity: "50",
  currency: "BRL",
  source: "import",
  gross_amount: null,
  per_share: null,
  per_unit: null,
  reimbursement: false,
  import_file_name: "movimentacao.xlsx",
  created_at: "2026-12-01T10:00:00Z",
  edited_at: null,
};

describe("IncomeForm: provento do extrato", () => {
  it("mostra a data com opcional à vista, sem esconder em 'Mais detalhes'", () => {
    const html = renderToStaticMarkup(<IncomeForm event={imported} onSaved={() => undefined} />);
    expect(html).toContain("Data com (opcional)");
    expect(html).toContain("a conferência usa as");
    const details = html.slice(html.indexOf("<details"));
    expect(details).not.toContain("Data com");
    expect(details).toContain("Quantidade que rendeu");
  });

  it("devolve a data com já guardada no campo", () => {
    const html = renderToStaticMarkup(
      <IncomeForm event={{ ...imported, ex_date: "2024-08-15" }} onSaved={() => undefined} />,
    );
    expect(html).toContain('value="2024-08-15"');
    expect(html).toContain("Salvar alterações");
  });

  it("o lançamento novo, por cota, segue com a data com obrigatória do jeito de antes", () => {
    const html = renderToStaticMarkup(<IncomeForm onSaved={() => undefined} />);
    expect(html).toContain("Valor por cota");
    expect(html).not.toContain("Data com (opcional)");
    expect(html).toContain("Registrar provento");
  });
});

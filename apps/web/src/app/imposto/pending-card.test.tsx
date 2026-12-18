import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IrpfPending } from "@/lib/api";

import { PendingCard } from "./annual-tax";

const CDB: IrpfPending = {
  name: "CDB Banco",
  asset_class: "renda_fixa",
  currency: "BRL",
  code_hint: "04.02 (CDB, RDB) ou 04.03 (LCI, LCA, CRI, CRA)",
  reason: "Sugestão: o valor aplicado (aportes menos resgates, sem o rendimento).",
  quantity: null,
  cost: null,
  invested_before: "0.00",
  invested: "700.00",
};
const FUND: IrpfPending = {
  ...CDB,
  name: "Fundo DI",
  asset_class: "fundos",
  invested_before: null,
  invested: null,
};

describe("PendingCard", () => {
  it("renda fixa mostra o valor aplicado dos dois anos para copiar", () => {
    const html = renderToStaticMarkup(
      <PendingCard pending={[CDB, FUND]} year={2025} hidden={false} />,
    );
    expect(html).toContain("Valor aplicado em 31/12/2024");
    expect(html).toContain("Valor aplicado em 31/12/2025");
    expect(html).toMatch(/R\$\s700,00/);
    expect(html).toContain("Copiar valor aplicado em 31/12/2025 de CDB Banco");
    expect(html.match(/Valor aplicado em 31\/12\/2025/g)).toHaveLength(1);
  });

  it("com valores ocultos, nada de valor nem botão de copiar", () => {
    const html = renderToStaticMarkup(<PendingCard pending={[CDB]} year={2025} hidden />);
    expect(html).not.toContain("700,00");
    expect(html).not.toContain("Copiar valor aplicado");
  });
});

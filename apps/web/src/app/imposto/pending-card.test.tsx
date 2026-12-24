import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { IrpfPending } from "@/lib/api";

import { PendingCard } from "./annual-tax";

const CDB: IrpfPending = {
  name: "CDB Banco",
  asset_class: "renda_fixa",
  currency: "BRL",
  code_hint: "04.02 (CDB, RDB) ou 04.03 (LCI, LCA, CRI, CRA)",
  reason: "Sugestão: o valor aplicado (o custo do que ainda está investido, sem o rendimento).",
  quantity: null,
  cost: null,
  invested_before: "0.00",
  invested: "727.27",
  receivable: null,
  cost_pending: false,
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
    expect(html).toMatch(/R\$\s727,27/);
    expect(html).toContain("Copiar valor aplicado em 31/12/2025 de CDB Banco");
    expect(html.match(/Valor aplicado em 31\/12\/2025/g)).toHaveLength(1);
  });

  it("com valores ocultos, nada de valor nem botão de copiar", () => {
    const html = renderToStaticMarkup(<PendingCard pending={[CDB]} year={2025} hidden />);
    expect(html).not.toContain("727,27");
    expect(html).not.toContain("Copiar valor aplicado");
  });

  it("JCP a receber em 31/12 mostra o valor, sem código (dúvida 30)", () => {
    const jcp: IrpfPending = {
      name: "ITSA4",
      asset_class: "acoes",
      currency: "BRL",
      code_hint: null,
      reason: "JCP aprovado em 20/12/2025 e pago em 15/01/2026. Confira com um contador.",
      quantity: null,
      cost: null,
      invested_before: null,
      invested: null,
      receivable: "15.00",
      cost_pending: false,
    };
    const html = renderToStaticMarkup(<PendingCard pending={[jcp]} year={2025} hidden={false} />);
    expect(html).toContain("A receber em 31/12/2025");
    expect(html).toMatch(/R\$\s15,00/);
    expect(html).toContain("Copiar valor a receber em 31/12/2025 de ITSA4");
    expect(html).not.toContain("Código provável");
    const off = renderToStaticMarkup(<PendingCard pending={[jcp]} year={2025} hidden />);
    expect(off).not.toContain("15,00");
  });
});

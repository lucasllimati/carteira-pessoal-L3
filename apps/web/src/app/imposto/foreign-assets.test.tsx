import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { ForeignHolding } from "@/lib/api";

import { ForeignAssetsCard } from "./foreign-assets";

const VOO: ForeignHolding = {
  ticker: "VOO",
  asset_class: "etfs_exterior",
  group: "03",
  code: "01",
  code_label: "Ações (inclusive as listadas em bolsa)",
  country: "Estados Unidos",
  quantity_before: "0",
  cost_before_usd: "0.00",
  cost_before_brl: "0.00",
  quantity: "1",
  cost_usd: "500.00",
  cost_brl: "2500.00",
  description: "1 cota VOO, negociada nos Estados Unidos, custo total de US$ 500,00",
  cost_pending: false,
};

describe("ForeignAssetsCard", () => {
  it("mostra código, país, custo em reais e em dólar e a discriminação", () => {
    const html = renderToStaticMarkup(
      <ForeignAssetsCard holdings={[VOO]} year={2025} confirmed hidden={false} />,
    );
    expect(html).toContain("Bens e Direitos do exterior");
    expect(html).toContain("Grupo 03, código 01");
    expect(html).toContain("Estados Unidos");
    expect(html).toContain("Situação em 31/12/2024");
    expect(html).toContain("Situação em 31/12/2025");
    expect(html).toMatch(/R\$\s2\.500,00/);
    expect(html).toMatch(/US\$\s500,00/);
    expect(html).toContain("1 cota VOO, negociada nos Estados Unidos");
    expect(html).toContain("confira com um contador");
    expect(html).toContain("Sim, código VOO");
    expect(html).toContain("Ações (inclusive as listadas em bolsa)");
    expect(html).not.toContain("ainda não foi conferida");
  });

  it("ano sem tabela de códigos conferida não inventa código", () => {
    const html = renderToStaticMarkup(
      <ForeignAssetsCard
        holdings={[{ ...VOO, group: null, code: null, code_label: null }]}
        year={2027}
        confirmed={false}
        hidden={false}
      />,
    );
    expect(html).toContain("Tabela de 2027 ainda não conferida");
    expect(html).toContain("programa de 2028 ainda não foi conferida");
    expect(html).not.toContain("Grupo 03");
  });

  it("com valores ocultos, nada de valor nem descrição", () => {
    const html = renderToStaticMarkup(
      <ForeignAssetsCard holdings={[VOO]} year={2025} confirmed hidden />,
    );
    expect(html).not.toContain("2.500,00");
    expect(html).not.toContain("custo total");
    expect(html).toContain("Descrição oculta.");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { WhatIf } from "@/components/what-if-modal";
import type { ClassSlice, SideAsset, WatchItem } from "@/lib/api";

import { WatchedRow } from "./watched-box";

const item = {
  ticker: "WEGE3",
  currency: "BRL",
  asset_class: "acoes",
  note: null,
  market_price: "40.00",
} as WatchItem;
const side = {
  code: "WEGE3",
  price_total: "12.50",
  paid_12m: "1.20",
  yield_pct: "3.00",
  last_close: "39.00",
} as SideAsset;
const row = (found: SideAsset | null, loading = false) =>
  renderToStaticMarkup(
    <WatchedRow item={item} side={found} loading={loading} onEdit={() => undefined} />,
  );

describe("WatchedRow", () => {
  it("mostra preço, desempenho, proventos e yield", () => {
    const html = row(side);
    for (const text of ["40,00", "12,50%", "1,20", "3,00%"]) expect(html).toContain(text);
  });
  it("sem resposta, traço; carregando, reticências", () => {
    expect(row(null).match(/>—</g)).toHaveLength(3);
    expect(row(null, true).match(/>…</g)).toHaveLength(3);
  });
});

describe("WhatIf", () => {
  const render = (hidden: boolean) =>
    renderToStaticMarkup(
      <WhatIf
        watch={[item]}
        positions={[]}
        classes={[{ asset_class: "fiis", current_value: "987.00", currency: "BRL" } as ClassSlice]}
        currency="BRL"
        hidden={hidden}
      />,
    );
  it("diz que é simulação e parte do peso de hoje", () => {
    const html = render(false);
    expect(html).toContain("nada é gravado");
    expect(html).toContain("100,00%");
  });
  it("com os valores ocultos, nem total nem barra", () => {
    const html = render(true);
    expect(html).not.toContain("987");
    expect(html).not.toContain("width:");
  });
});

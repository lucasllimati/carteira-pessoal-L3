import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { WhatIf } from "@/components/what-if-modal";
import type { ClassSlice, SideAsset, WatchItem } from "@/lib/api";

import { WatchedCard, WatchedRow } from "./watched-rows";

const item = {
  ticker: "WEGE3",
  currency: "BRL",
  asset_class: "acoes",
  note: "Comprar em breve",
  market_price: "40.00",
  day_change_pct: "1.25",
  ceiling_price: "50.00",
  ceiling_gap_pct: "20.00",
} as WatchItem;
const side = {
  code: "WEGE3",
  paid_12m: "1.20",
  yield_pct: "3.00",
  last_close: "39.00",
  total: "12.50",
  price_values: ["100", "110"],
  dates: ["2026-12-01", "2026-12-20"],
} as SideAsset & { dates: string[] };
const props = { days: 30, bookValues: new Map(), onEdit: () => undefined };
const row = (found: typeof side | null, loading = false) =>
  renderToStaticMarkup(
    <table>
      <tbody>
        <WatchedRow
          {...props}
          columns={["ticker", "quantity", "price", "trend", "yield", "income", "weight", "buy"]}
          asset={{ item, side: found }}
          loading={loading}
        />
      </tbody>
    </table>,
  );

describe("WatchedRow", () => {
  it("mostra o que dá para saber sem ter o ativo e traço no resto", () => {
    const html = row(side);
    for (const text of ["acompanhando", "Comprar em breve", "40,00", "+10,00%", "3,00%", "1,20"]) {
      expect(html).toContain(text);
    }
    expect(html).toContain("abaixo do seu teto");
    expect(html).toContain('aria-label="Editar WEGE3, acompanhado"');
    // Quantidade e peso: não há.
    expect(html.match(/>—</g)).toHaveLength(2);
  });
  it("usa o teto no lugar do preço médio e traz o ano, a faixa e o setor", () => {
    const html = renderToStaticMarkup(
      <table>
        <tbody>
          <WatchedRow
            {...props}
            columns={[
              "ticker",
              "average",
              "trend",
              "result",
              "total_return",
              "income",
              "yield_on_cost",
            ]}
            asset={{ item, side, profile: { sector: "Bens industriais", segment: "Motores" } }}
            loading={false}
          />
        </tbody>
      </table>,
    );
    for (const text of [
      "Bens industriais · Motores",
      "50,00",
      "20,00%",
      "abaixo do teto",
      "+12,50%",
      "2,40%", // 1,20 ÷ 50,00
      "35,45", // menor do ano: 39 × 100 ÷ 110
    ])
      expect(html).toContain(text);
    expect(html).not.toContain(">—<");
  });
  it("sem resposta, traço; carregando, reticências", () => {
    expect(row(null).match(/>—</g)).toHaveLength(5);
    expect(row(null, true).match(/>…</g)).toHaveLength(3);
  });
  it("no celular, sem cotações, só o nome, a nota e o teto", () => {
    const html = renderToStaticMarkup(
      <WatchedCard {...props} asset={{ item, side: null }} loading={false} showMarket={false} />,
    );
    expect(html).toContain("WEGE3");
    expect(html).not.toContain("40,00");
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

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { AssetPublicHistory } from "@/lib/api";

import { PublicHistoryBody, PublicHistoryCard } from "./public-history-card";

const render = (data: Partial<AssetPublicHistory>) =>
  renderToStaticMarkup(
    <PublicHistoryBody
      today="2026-12-24"
      price="100.00"
      data={{
        ticker: "ZZZZ",
        currency: "USD",
        dividends: [],
        splits: [],
        years: [],
        last_12_months: "0",
        ...data,
      }}
    />,
  );

describe("O que o ativo já pagou", () => {
  it("sem cotações ligadas só busca no clique", () => {
    const html = renderToStaticMarkup(
      <PublicHistoryCard ticker="ZZZZ" currency="USD" quotes={false} price={null} />,
    );
    expect(html).toContain("Buscar histórico");
    expect(html).not.toContain("Buscando o histórico");
  });

  it("diz que nunca pagou e ainda mostra o desdobramento", () => {
    const html = render({
      splits: [{ ex_date: "2022-08-25", numerator: "3", denominator: "1" }],
    });
    expect(html).toContain("nenhum provento de ZZZZ");
    expect(html).toContain("cada ação virou 3");
  });

  it("lista os proventos em dólar e mostra o resto sob demanda", () => {
    const dividends = Array.from({ length: 10 }, (_, i) => ({
      ex_date: `2026-${String(10 - i).padStart(2, "0")}-01`,
      per_share: "0.27",
    }));
    const html = render({
      dividends,
      years: [{ year: 2026, per_share: "2.7", payments: 10 }],
      last_12_months: "2.7",
    });
    expect(html).toContain("2,70%");
    expect(html).toContain("10 proventos por data-ex");
    expect(html).toContain("01/10/2026");
    expect(html).not.toContain("01/01/2026");
    expect(html).toContain("Nenhum desde 2000.");
  });
});

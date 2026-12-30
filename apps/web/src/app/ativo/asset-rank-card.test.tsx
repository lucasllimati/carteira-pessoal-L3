import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CompareTable } from "@/app/analise/comparar/compare-view";
import type { SideAsset } from "@/lib/api";
import { factsOf, INDICATORS } from "@/lib/indicators";

import { RankList, RankTiles } from "./asset-rank-card";
import { MarketPlaceText } from "./fund-report-card";

const facts = [
  ["AAAA3", "5.00"],
  ["BBBB3", "9.00"],
  ["CCCC3", null],
].map(([code, total]) =>
  factsOf(
    code as string,
    {
      code,
      currency: "BRL",
      last_close: "10",
      total,
      values: [],
      price_values: [],
    } as unknown as SideAsset,
    null,
    null,
  ),
);
const text = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

describe("colocação do ativo", () => {
  it("diz o número e o lugar entre quem tem o dado", () => {
    expect(text(renderToStaticMarkup(<RankTiles code="AAAA3" facts={facts} />))).toContain(
      "2º de 2",
    );
  });
  it("a lista completa marca o ativo e diz quem ficou sem o dado", () => {
    const html = renderToStaticMarkup(
      <RankList indicator={INDICATORS[0]} facts={facts} code="AAAA3" />,
    );
    expect(html.indexOf("BBBB3")).toBeLessThan(html.indexOf("AAAA3"));
    expect(html.match(/aria-current="true"/g)).toHaveLength(1);
    expect(html).toContain("Sem o dado: CCCC3.");
  });
  it("sem nenhum número, diz que o Yahoo não respondeu", () => {
    expect(renderToStaticMarkup(<RankTiles code="CCCC3" facts={facts} />)).toContain(
      "não tem preço para CCCC3",
    );
  });
  it("o FII diz o tamanho entre todos do mercado, sem chamar de qualidade", () => {
    const html = renderToStaticMarkup(
      <MarketPlaceText
        places={{ ticker: "ZZZZ11", net_worth: { place: 3, total: 412 }, holders: null }}
      />,
    );
    expect(text(html)).toContain("412 FIIs");
    expect(html).toContain("3º em patrimônio");
    expect(html).toContain("não qualidade");
  });
});

describe("CompareTable", () => {
  it("põe o lugar de cada um e traço em quem não tem o número", () => {
    const html = text(renderToStaticMarkup(<CompareTable facts={facts} own={[]} />));
    expect(html).toContain("Rentabilidade com proventos");
    expect(html).toMatch(/\+5,00% 2 ?º/);
    expect(html).toMatch(/\+9,00% 1 ?º/);
    expect(html).toContain("—");
  });
});

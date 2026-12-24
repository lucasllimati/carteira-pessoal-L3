import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { CostGap } from "@/lib/api";

import { CostGapNotice } from "./cost-gap-notice";

const gaps = (n: number, kind: CostGap["kind"] = "shortfall"): CostGap[] =>
  Array.from({ length: n }, (_, i) => ({
    ticker: `ABCD${i}`,
    trade_date: "2026-03-10",
    kind,
  }));
const html = (list: CostGap[], year?: number) =>
  renderToStaticMarkup(<CostGapNotice gaps={list} year={year} />);

describe("CostGapNotice", () => {
  it("some quando não falta nada", () => {
    expect(html([])).toBe("");
  });

  it("diz quantas, quais e leva para corrigir", () => {
    const page = html([{ ticker: "VOO", trade_date: "2026-03-10", kind: "shortfall" }]);

    expect(page).toContain("Falta o custo de 1 venda");
    expect(page).toContain('href="/ativo?codigo=VOO"');
    expect(page).toContain("10/03/2026");
    expect(page).toContain("antes de pagar ou declarar");
    expect(page).not.toContain("31/12");
  });

  it("na declaração, avisa também a posição em 31/12 quando falta uma compra", () => {
    expect(html(gaps(2), 2026)).toContain("posição em 31/12/2026");
    expect(html(gaps(2), 2025)).toContain("posição em 31/12/2025");
    expect(html(gaps(2, "cost"), 2026)).not.toContain("31/12");
    // A venda de um ano anterior já zerou o ativo: 31/12 deste ano não muda.
    expect(html(gaps(2), 2027)).not.toContain("31/12");
  });

  it("mostra os primeiros e conta o resto", () => {
    const page = html(gaps(8));

    expect(page).toContain("Falta o custo de 8 vendas");
    expect(page.match(/<li/g)).toHaveLength(6);
    expect(page).toContain("E mais 2 ativos");
  });
});

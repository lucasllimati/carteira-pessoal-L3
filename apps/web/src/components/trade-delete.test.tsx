import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { TradeItem } from "@/lib/api";

import { TradeDelete } from "./trade-delete";
import { TradeForm } from "./trade-form";

vi.mock("./portfolio-provider", () => ({
  usePortfolio: () => ({ quotes: false, hidden: false, retry: async () => undefined }),
}));

function trade(overrides: Partial<TradeItem> = {}): TradeItem {
  return {
    id: "t1",
    trade_date: "2025-08-22",
    ticker: "ITSA4",
    side: "buy",
    quantity: "166",
    unit_price: "19.69",
    fees: "0.00",
    total: "3268.54",
    currency: "BRL",
    source: "import",
    import_id: "i1",
    import_file_name: "movimentacao.xlsx",
    created_at: "2026-12-01T10:00:00Z",
    edited_at: null,
    is_settlement_date: true,
    institution: null,
    accepts_shortfall: false,
    ...overrides,
  };
}

describe("TradeDelete", () => {
  it("começa só com o botão, sem pedir confirmação nem mostrar erro", () => {
    const html = renderToStaticMarkup(<TradeDelete trade={trade()} onDeleted={() => undefined} />);
    expect(html).toContain("Excluir lançamento");
    expect(html).not.toContain("Sim, excluir");
    expect(html).not.toContain("Não, manter");
    expect(html).toContain('role="alert"');
  });
});

describe("TradeForm", () => {
  it("oferece excluir só ao corrigir um lançamento salvo e com quem tratar a exclusão", () => {
    const noop = () => undefined;
    const saved = renderToStaticMarkup(
      <TradeForm trade={trade()} onSaved={noop} onDeleted={noop} />,
    );
    expect(saved).toContain("Excluir lançamento");

    const withoutHandler = renderToStaticMarkup(<TradeForm trade={trade()} onSaved={noop} />);
    expect(withoutHandler).not.toContain("Excluir lançamento");

    const created = renderToStaticMarkup(
      <TradeForm trade={null} onSaved={noop} onDeleted={noop} />,
    );
    expect(created).not.toContain("Excluir lançamento");
  });
});

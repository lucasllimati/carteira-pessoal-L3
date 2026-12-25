import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { TradeItem } from "@/lib/api";
import { todayIso } from "@/lib/forms";

import { TradeForm } from "./trade-form";

vi.mock("./portfolio-provider", () => ({
  usePortfolio: () => ({ quotes: false, hidden: false, retry: async () => undefined }),
}));

const NOTE = "Você está lançando uma venda";

function trade(overrides: Partial<TradeItem> = {}): TradeItem {
  return {
    id: "t1",
    trade_date: "2025-08-22",
    ticker: "VOO",
    side: "buy",
    quantity: "2",
    unit_price: "100.5",
    fees: "0.00",
    total: "201.00",
    currency: "USD",
    source: "manual",
    import_id: null,
    import_file_name: null,
    created_at: "2026-12-01T10:00:00Z",
    edited_at: null,
    is_settlement_date: false,
    institution: null,
    accepts_shortfall: false,
    ...overrides,
  };
}

function render(props: Partial<React.ComponentProps<typeof TradeForm>> = {}) {
  return renderToStaticMarkup(<TradeForm trade={null} onSaved={() => undefined} {...props} />);
}

const missing = { ticker: "VOO", quantity: "1.5", unitPrice: null, currency: "USD" } as const;

describe("TradeForm: compra ou venda", () => {
  it("começa como compra, em verde e sem o aviso de venda", () => {
    const html = render();
    expect(html).toContain("Adicionar compra");
    expect(html).not.toContain(NOTE);
    expect(html).not.toContain("bg-loss");
  });

  it("na venda, o lado, o aviso e o botão ficam em vermelho", () => {
    const html = render({ prefill: { ...missing, side: "sell" } });
    expect(html).toContain("Adicionar venda");
    expect(html).not.toContain("Adicionar compra");
    expect(html).toContain(NOTE);
    expect(html.match(/bg-loss/g)).toHaveLength(2);
  });

  it("corrigir uma venda salva também fica em vermelho", () => {
    const html = render({ trade: trade({ side: "sell" }) });
    expect(html).toContain(NOTE);
    expect(html).toContain("Salvar alterações");
  });

  it("o lançamento que falta no passado abre com a data em branco, não a de hoje", () => {
    const html = render({ prefill: { ...missing, side: "buy", date: "" } });
    expect(html).toContain('value="1,5"');
    expect(html).not.toContain(todayIso());
    expect(render({ prefill: missing })).toContain(todayIso());
  });
});

describe("TradeForm: corretora", () => {
  it("mostra a corretora salva e não sugere outra por cima", () => {
    const html = render({
      trade: trade({ institution: "Avenue" }),
      trades: [trade({ institution: "Nomad" })],
    });
    expect(html).toContain('<option value="=Avenue" selected="">');
    expect(html).not.toContain("Usar Nomad");
  });

  it("com o campo vazio, oferece a última corretora do mesmo ativo", () => {
    const trades = [trade({ institution: "Nomad" }), trade({ id: "t2", ticker: "IVV" })];
    expect(render({ prefill: missing, trades })).toContain("Usar Nomad, a última de VOO");
    expect(render({ prefill: { ...missing, ticker: "IVV" }, trades })).not.toContain("a última de");
  });

  it("as corretoras que a pessoa já usa vêm primeiro na lista", () => {
    const html = render({ trades: [trade({ institution: "Corretora da Ana" })] });
    expect(html).toMatch(/Que você já usa"><option value="=Corretora da Ana">/);
  });
});

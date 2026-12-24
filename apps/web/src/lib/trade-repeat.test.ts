import { describe, expect, it } from "vitest";

import type { TradeItem } from "./api";
import { lastBuy, repeatValues } from "./trade-repeat";

const trade = (id: string, trade_date: string, extra: Partial<TradeItem> = {}): TradeItem => ({
  id,
  trade_date,
  ticker: "ITSA4",
  side: "buy",
  quantity: "100",
  unit_price: "10.50",
  fees: "1.20",
  total: "1051.20",
  currency: "BRL",
  source: "manual",
  import_id: null,
  import_file_name: null,
  created_at: `${trade_date}T12:00:00Z`,
  edited_at: null,
  is_settlement_date: false,
  institution: null,
  accepts_shortfall: false,
  ...extra,
});

describe("repeatValues", () => {
  it("copia ativo, operação, quantidade, custos e moeda; data de hoje e preço vazio", () => {
    expect(repeatValues(trade("a", "2026-11-10"), "2026-12-13")).toEqual({
      trade_date: "2026-12-13",
      ticker: "ITSA4",
      side: "buy",
      quantity: "100",
      unit_price: "",
      fees: "1,20",
      currency: "BRL",
      institution: "",
    });
  });

  it("copia a corretora do lançamento repetido", () => {
    const values = repeatValues(trade("a", "2026-11-10", { institution: "Avenue" }), "2026-12-13");

    expect(values.institution).toBe("Avenue");
  });

  it("sem custos, o campo fica vazio; quantidade fracionária com vírgula", () => {
    const values = repeatValues(
      trade("a", "2026-11-10", { fees: "0.00", quantity: "0.5" }),
      "2026-12-13",
    );

    expect([values.fees, values.quantity]).toEqual(["", "0,5"]);
  });
});

describe("lastBuy", () => {
  it("a compra mais recente pela data e, no mesmo dia, pela criação", () => {
    const trades = [
      trade("a", "2026-11-10"),
      trade("b", "2026-12-01", { side: "sell" }),
      trade("c", "2026-11-20", { created_at: "2026-11-20T09:00:00Z" }),
      trade("d", "2026-11-20", { created_at: "2026-11-20T15:00:00Z", ticker: "BBAS3" }),
    ];

    expect(lastBuy(trades)?.id).toBe("d");
  });

  it("sem compra, nada", () => {
    expect(lastBuy([trade("b", "2026-12-01", { side: "sell" })])).toBeNull();
  });
});

describe("bordas (revisão 2026-12-14, QA)", () => {
  it("repete em dólar e com 10 casas na quantidade", () => {
    const usd = trade("u", "2026-12-01", { currency: "USD", quantity: "0.1234567891", fees: "0" });
    expect(repeatValues(usd, "2026-12-14")).toMatchObject({
      currency: "USD",
      quantity: "0,1234567891",
      fees: "",
    });
  });

  it("empate na data e na criação: fica a primeira da lista", () => {
    const a = trade("a", "2026-12-10");
    const b = trade("b", "2026-12-10");
    expect(lastBuy([a, b])?.id).toBe("a");
  });

  it("criação com frações de segundo conta como mais tarde que a hora cheia", () => {
    const whole = trade("w", "2026-12-10", { created_at: "2026-12-10T12:00:00+00:00" });
    const later = trade("l", "2026-12-10", { created_at: "2026-12-10T12:00:00.250000+00:00" });
    expect(lastBuy([whole, later])?.id).toBe("l");
    expect(lastBuy([later, whole])?.id).toBe("l");
  });
});

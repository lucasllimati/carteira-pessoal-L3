import { expect, it } from "vitest";

import type { TradeItem } from "./api";
import { kindsOf, movedIn, SOLD_KEY, yearPair } from "./trade-breakdown";

const trade = (
  trade_date: string,
  ticker: string,
  side: "buy" | "sell",
  total: string,
  currency: "BRL" | "USD" = "BRL",
) => ({ trade_date, ticker, side, total, currency }) as TradeItem;

const POSITIONS = [
  { ticker: "ITSA4", currency: "BRL" as const, asset_class: "acoes" as const },
  { ticker: "VOO", currency: "USD" as const, asset_class: "etfs_exterior" as const },
];
const TRADES = [
  trade("2025-03-10", "ITSA4", "buy", "100.00"),
  trade("2025-11-10", "ITSA4", "buy", "999.00"),
  trade("2026-03-10", "ITSA4", "buy", "150.00"),
  trade("2026-04-10", "FOI3", "sell", "40.00"),
  trade("2026-04-11", "VOO", "buy", "10.00", "USD"),
];

it("põe cada lançamento no tipo do ativo e soma o dólar em reais só em Tudo", () => {
  const reais = movedIn(TRADES, POSITIONS, "BRL", null);
  expect(reais.map((m) => m.key)).toEqual(["acoes", "acoes", "acoes", SOLD_KEY]);
  const all = movedIn(TRADES, POSITIONS, "BRL", "5.00");
  expect(all.at(-1)).toMatchObject({ key: "etfs_exterior", amount: "50.00" });
  expect(
    kindsOf(all, POSITIONS)
      .map((k) => k.name)
      .at(-1),
  ).toBe("Ativos que já saíram");
});

it("compara o ano com o anterior até o mesmo dia", () => {
  const pair = yearPair(movedIn(TRADES, POSITIONS, "BRL", null), "buy", "2026-06-15");
  expect(pair.now).toEqual({ bought: "150.00", sold: "40.00" });
  expect(pair.before).toEqual({ bought: "100.00", sold: "0.00" }); // novembro fica de fora
  expect(pair.months[2]).toMatchObject({ now: "150.00", before: "100.00", future: false });
  expect(pair.months[10]).toMatchObject({ now: "0.00", before: "999.00", future: true });
});

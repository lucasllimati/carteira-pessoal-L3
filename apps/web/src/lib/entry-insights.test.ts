import { describe, expect, it } from "vitest";

import type { FinanceTransaction } from "./api";
import {
  biggestMoves,
  canCompare,
  currenciesOf,
  cutDay,
  groupRows,
  monthBefore,
  piecesOf,
  timeline,
  totalOf,
  untilCut,
} from "./entry-insights";
import type { FinanceCategory } from "./finance";
import { NO_FILTERS } from "./transaction-filters";

const categories = [
  { id: "m", name: "Mercado", kind: "expense", neutral: false },
  { id: "l", name: "Lazer", kind: "expense", neutral: false },
  { id: "s", name: "Salário", kind: "income", neutral: false },
  { id: "i", name: "Investimentos", kind: "expense", neutral: true },
] as FinanceCategory[];
let n = 0;
const tx = (over: Partial<FinanceTransaction>) =>
  ({
    id: `t${n++}`,
    account_id: "a",
    posted_on: "2026-12-10",
    amount: "-100.00",
    currency: "BRL",
    description: "LOJA EXEMPLO",
    category_id: "m",
    subcategory_id: null,
    transfer_id: null,
    reimbursed: "0.00",
    own_share: null,
    parts: [],
    ...over,
  }) as FinanceTransaction;
const pieces = (items: FinanceTransaction[], only?: Parameters<typeof piecesOf>[3]) =>
  piecesOf(items, categories, new Set(["card"]), only);
const names = (by: string, id: string | null) => id ?? `sem ${by}`;

describe("o que conta", () => {
  it("fora transferência, investimento e o que é de outra pessoa", () => {
    const found = pieces([
      tx({}),
      tx({ transfer_id: "x" }),
      tx({ category_id: "i" }),
      tx({ amount: "-80.00", reimbursed: "80.00" }),
      tx({ amount: "-90.00", own_share: "30.00" }),
      tx({ amount: "500.00", category_id: "s" }),
    ]);
    expect(totalOf(found, "out")).toBe("130.00");
    expect(totalOf(found, "in")).toBe("500.00");
  });

  it("o estorno abate o gasto, pela categoria ou pelo cartão", () => {
    const found = pieces([
      tx({}),
      tx({ amount: "20.00" }),
      tx({ amount: "5.00", category_id: null, account_id: "card" }),
    ]);
    expect([totalOf(found, "out"), totalOf(found, "in")]).toEqual(["75.00", "0.00"]);
  });

  it("em partes, cada uma na sua categoria e a soma não muda", () => {
    const item = tx({
      amount: "-100.00",
      own_share: "50.01",
      parts: [{ category_id: "l", subcategory_id: "v", amount: "33.33" }],
    });
    const rows = groupRows(pieces([item]), [], "out", "category", names);
    expect(rows.map((r) => [r.key, r.now])).toEqual([
      ["m", "33.35"],
      ["l", "16.66"],
    ]);
    expect(totalOf(pieces([item], { category: "l" }), "out")).toBe("16.66");
    expect(totalOf(pieces([item], { category: "l", subcategory: "outra" }), "out")).toBe("0.00");
  });
});

describe("grupos e comparação", () => {
  const now = pieces([
    tx({ description: "MERCADO SOL 12/03" }),
    tx({ description: "Mercado Sol 15/04", amount: "-50.00" }),
    tx({ category_id: "l", description: "CINEMA", amount: "-30.00" }),
  ]);
  const before = pieces([
    tx({ amount: "-60.00", description: "MERCADO SOL" }),
    tx({ category_id: null, amount: "-300.00", description: "FEIRA" }),
  ]);

  it("junta agora e antes, com a diferença e a largura contra o maior", () => {
    const rows = groupRows(now, before, "out", "category", names);
    expect(rows.map((r) => [r.key, r.now, r.before, r.diff, r.count])).toEqual([
      ["m", "150.00", "60.00", "90.00", 2],
      ["l", "30.00", "0.00", "30.00", 1],
      ["none", "0.00", "300.00", "-300.00", 0],
    ]);
    expect(rows[2].widthBefore).toBe(100);
    expect(rows[0].width).toBe(50);
    const { up, down } = biggestMoves(rows);
    expect([up?.key, down?.key]).toEqual(["m", "none"]);
    expect(biggestMoves([])).toEqual({ up: null, down: null });
  });

  it("o mesmo lugar com número diferente é um só", () => {
    const rows = groupRows(now, before, "out", "place", names);
    expect(rows.map((r) => r.key)).toEqual(["mercado sol", "cinema", "feira"]);
  });

  it("pela forma de pagamento; sem saber, o banco não diz", () => {
    const items = [tx({}), tx({ amount: "-40.00" })];
    const ways = new Map([[items[0].id, "pix" as const]]);
    const rows = groupRows(pieces(items), [], "out", "way", names, ways);
    expect(rows.map((r) => [r.key, r.now])).toEqual([
      ["pix", "100.00"],
      ["other", "40.00"],
    ]);
  });
});

describe("no tempo", () => {
  it("todos os dias do mês, com o que sobrou até ali", () => {
    const days = timeline(
      pieces([
        tx({ amount: "500.00", category_id: "s", posted_on: "2026-12-05" }),
        tx({ posted_on: "2026-12-10" }),
      ]),
      "2026-12",
      false,
    );
    expect(days).toHaveLength(31);
    expect(days[4]).toEqual({ key: "2026-12-05", out: "0.00", in: "500.00", left: "500.00" });
    expect(days[30].left).toBe("400.00");
    expect(timeline(pieces([tx({})]), "2026-12", true).map((m) => m.out)[11]).toBe("100.00");
  });

  it("no período que corre, os dois lados vão até hoje", () => {
    expect(cutDay("2026-12", false, "2026-12-29")).toBe("29");
    expect(cutDay("2026-11", false, "2026-12-29")).toBeNull();
    expect(cutDay("2026-03", true, "2026-12-29")).toBe("12-29");
    const items = [tx({ posted_on: "2026-11-28" }), tx({ posted_on: "2026-11-30" })];
    expect(untilCut(items, "29", false)).toHaveLength(1);
    expect(untilCut(items, null, false)).toHaveLength(2);
    expect([monthBefore("2026-01", false), monthBefore("2026-05", true)]).toEqual([
      "2025-12",
      "2025-05",
    ]);
  });

  it("um dia só ou a ligação não têm com o que comparar", () => {
    expect(canCompare(NO_FILTERS)).toBe(true);
    expect(canCompare({ ...NO_FILTERS, day: "2026-12-10" })).toBe(false);
    expect(canCompare({ ...NO_FILTERS, link: "with" })).toBe(false);
  });

  it("o real vem primeiro entre as moedas", () => {
    expect(currenciesOf([tx({ currency: "USD" }), tx({})])).toEqual(["BRL", "USD"]);
  });
});

import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Position } from "./api";
import { searchBase } from "./search-all";

const entry = (id: string, posted_on: string, description: string, note: string | null = null) =>
  ({ id, posted_on, description, title: null, note }) as unknown as FinanceTransaction;
const base = {
  assets: [{ ticker: "ITSA4", name: "Itaúsa" } as Position],
  entries: [
    entry("a", "2026-01-10", "PADARIA QA"),
    entry("b", "2026-11-10", "PADARIA QA"),
    entry("c", "2026-12-01", "PIX", "conta da padaria"),
  ],
};

describe("busca única", () => {
  it("acha o ativo sem acento e o lançamento pela observação, do mais novo", () => {
    expect(searchBase(base, "itausa").assets.map((a) => a.ticker)).toEqual(["ITSA4"]);
    expect(searchBase(base, "padaria").entries.map((e) => e.id)).toEqual(["c", "b", "a"]);
  });

  it("com menos de 3 letras não procura", () => {
    expect(searchBase(base, "pa")).toEqual({ assets: [], entries: [] });
  });
});

import { describe, expect, it } from "vitest";

import type { ClassSlice, Position, WatchItem } from "./api";
import { notHeld, whatIf } from "./what-if";

const slice = (asset_class: string, current_value: string) =>
  ({ asset_class, current_value, currency: "BRL" }) as ClassSlice;
const held = { ticker: "ITSA4", market_value: "600.00", total_cost: "500.00" } as Position;
const classes = [slice("acoes", "600.00"), slice("renda_fixa", "400.00")];
const line = (rows: ReturnType<typeof whatIf>["classes"], key: string) =>
  rows.find((row) => row.key === key);

describe("whatIf", () => {
  it("soma na classe que já existe e abre a que não existe", () => {
    const result = whatIf(
      classes,
      [held],
      [
        { ticker: "WEGE3", asset_class: "acoes", amount: "500.00" },
        { ticker: "HGLG11", asset_class: "fiis", amount: "500.00" },
      ],
    );
    expect(result.total).toBe("2000.00");
    expect(line(result.classes, "acoes")).toMatchObject({ before: "60.00", after: "55.00" });
    expect(line(result.classes, "fiis")).toMatchObject({
      before: "0.00",
      after: "25.00",
      touched: true,
    });
    expect(line(result.classes, "renda_fixa")).toMatchObject({ after: "20.00", touched: false });
    expect(result.assets.map((row) => [row.key, row.after])).toEqual([
      ["ITSA4", "30.00"],
      ["HGLG11", "25.00"],
      ["WEGE3", "25.00"],
    ]);
  });
  it("sem valor, nada muda; carteira vazia não divide por zero", () => {
    const none = [{ ticker: "WEGE3", asset_class: "acoes" as const, amount: "0.00" }];
    expect(whatIf(classes, [held], none).assets).toHaveLength(1);
    expect(whatIf([], [], none)).toEqual({ total: "0.00", classes: [], assets: [] });
  });
  it("quem já está na carteira não entra na simulação", () => {
    const watch = [{ ticker: "ITSA4" }, { ticker: "WEGE3" }] as WatchItem[];
    expect(notHeld(watch, [held]).map((w) => w.ticker)).toEqual(["WEGE3"]);
  });
});

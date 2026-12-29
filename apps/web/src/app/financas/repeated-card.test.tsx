import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FinanceTransaction, RepeatedPair } from "@/lib/api";

import { RepeatedPairs } from "./repeated-card";

const entry = (id: string, origin: string) =>
  ({
    id,
    origin,
    description: "MERCADO QA",
    title: null,
    posted_on: "2026-11-10",
    amount: "-50.00",
    currency: "BRL",
  }) as unknown as FinanceTransaction;
const pair: RepeatedPair = { keep: entry("a", "ofx"), drop: entry("b", "manual") };
const html = (pairs: RepeatedPair[], hidden = false) =>
  renderToStaticMarkup(
    <RepeatedPairs
      pairs={pairs}
      hidden={hidden}
      busy={false}
      onDrop={() => {}}
      onKeep={() => {}}
    />,
  );

describe("parecem repetidos", () => {
  it("diz o que fica, o que sai e de onde veio cada um", () => {
    const text = html([pair]);
    for (const part of ["Fica", "do extrato", "Sai", "digitado", "Apagar o repetido", "50,00"]) {
      expect(text).toContain(part);
    }
  });

  it("some quando não há, e esconde o valor", () => {
    expect(html([])).toBe("");
    expect(html([pair], true)).not.toContain("50,00");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { YearAgoRow } from "@/lib/year-ago";

import { YearAgo } from "./year-ago-card";

const ROWS: YearAgoRow[] = [
  {
    key: "net_worth",
    kind: "money",
    then: "100000.00",
    now: "125000.00",
    change: "25000.00",
    changePct: "25.0",
  },
  { key: "savings", kind: "percent", then: "30.0", now: "20.0", change: "-10.0", changePct: null },
];
const text = (hidden: boolean) =>
  renderToStaticMarkup(<YearAgo rows={ROWS} past="2025-12" hidden={hidden} />).replaceAll(
    "\u00a0",
    " ",
  );

describe("YearAgo", () => {
  it("diz o valor de hoje, o de um ano atrás e a mudança em palavras", () => {
    const html = text(false);
    expect(html).toContain("Há um ano: R$ 100.000,00");
    expect(html).toContain("▲ R$ 25.000,00 a mais");
    expect(html).toContain("▼ 10,0 pontos a menos");
  });

  it("com os valores ocultos não conta nem se subiu", () => {
    expect(text(true)).not.toMatch(/125|100\.000|▲|▼|20,0/);
  });
});

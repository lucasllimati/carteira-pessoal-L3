import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { PendingCostNote } from "./pending-cost-note";

const row = (currency: "BRL" | "USD", cost_pending: boolean) => ({ currency, cost_pending });

describe("PendingCostNote", () => {
  it("counts only the pending assets of the currency on screen", () => {
    const positions = [row("BRL", true), row("BRL", false), row("USD", true)];

    expect(
      renderToStaticMarkup(<PendingCostNote positions={positions} currency="BRL" />),
    ).toContain("Inclui 1 ativo com custo a informar");
  });

  it("says nothing when every cost is known", () => {
    expect(
      renderToStaticMarkup(<PendingCostNote positions={[row("BRL", false)]} currency="BRL" />),
    ).toBe("");
  });
});

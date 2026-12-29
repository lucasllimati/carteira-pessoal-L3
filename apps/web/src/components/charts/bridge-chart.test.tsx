import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { BridgeChart, bridgeSpans, type BridgeStep } from "./bridge-chart";

const steps: BridgeStep[] = [
  { label: "Início", amount: "1000.00", text: "R$ 1.000", kind: "total" },
  { label: "Dinheiro novo", amount: "500.00", text: "R$ 500", kind: "change" },
  { label: "Mercado", amount: "-300.00", text: "−R$ 300", kind: "change" },
  { label: "Fim", amount: "1200.00", text: "R$ 1.200", kind: "total" },
];

it("cada mudança começa onde a anterior parou e o fim fecha a conta", () => {
  expect(bridgeSpans(steps)).toEqual([
    { from: 0, to: 1000 },
    { from: 1000, to: 1500 },
    { from: 1500, to: 1200 },
    { from: 0, to: 1200 },
  ]);
});

it("a perda tem cor de perda e o valor fica escrito", () => {
  const html = renderToStaticMarkup(<BridgeChart steps={steps} ariaLabel="Ponte" />);
  expect(html.match(/bg-loss/g)).toHaveLength(1);
  expect(html).toContain("−R$ 300");
});

import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { Position } from "@/lib/api";

import { RiskReturnBody } from "./risk-return-card";

const rows = [
  {
    position: { ticker: "ITSA4", currency: "BRL", asset_class: "acoes" } as unknown as Position,
    volatility: 22,
    change: 8,
    value: "1000.00",
  },
];
const html = (hidden: boolean, list = rows) =>
  renderToStaticMarkup(
    <RiskReturnBody rows={list} held={3} mine={12} market={18} currency="BRL" hidden={hidden} />,
  );

it("compara a oscilação com a do Ibovespa e conta quem ficou de fora", () => {
  const text = html(false);
  expect(text).toContain("menos que o Ibovespa");
  expect(text).toContain("2 ativos ficaram de fora");
  expect(text).toMatch(/ITSA4: Oscilação 22,00%/);
});

it("com valores ocultos, não desenha nem diz se balança mais ou menos", () => {
  const text = html(true);
  expect(text).not.toMatch(/22,00|1\.000|menos que o Ibovespa/);
  expect(text).toContain("Gráfico escondido");
});

it("sem histórico, diz do que precisa", () => {
  expect(html(false, [])).toContain("60 pregões");
});

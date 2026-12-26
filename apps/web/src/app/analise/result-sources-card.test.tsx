import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { ResultBreakdown } from "./result-sources-card";

const row = (ticker: string, gain: string) => ({
  ticker,
  asset_class: "acoes" as const,
  start: "0.00",
  end: "0.00",
  money_in: "0.00",
  income: "0.00",
  gain,
});
const html = (hidden: boolean) =>
  renderToStaticMarkup(
    <ResultBreakdown
      assets={[row("ITSA4", "10.00"), row("PETR4", "-4.00")]}
      assetClass={null}
      currency="BRL"
      hidden={hidden}
      since="2026-12-09"
    />,
  );

it("com valores ocultos, não diz quem ganhou nem quem perdeu", () => {
  expect(html(false)).toMatch(/Puxaram para cima.*ITSA4.*Puxaram para baixo.*PETR4/);
  expect(html(true)).not.toMatch(/ITSA4|PETR4|Puxaram/);
});

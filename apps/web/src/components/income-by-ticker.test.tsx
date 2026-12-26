import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { IncomeByTicker } from "./income-by-ticker";

const render = (count: number) =>
  renderToStaticMarkup(
    <IncomeByTicker
      items={Array.from({ length: count }, (_, i) => ({ ticker: `ZZZ${i}`, amount: `${i}.00` }))}
      money={(value) => `R$ ${value}`}
    />,
  );

describe("IncomeByTicker", () => {
  it("lista curta aparece inteira, sem botão", () => {
    expect(render(8)).not.toContain("<button");
    expect(render(8)).not.toContain("hidden print:flex");
  });

  it("lista longa mostra oito na tela e leva todos para a impressão", () => {
    const html = render(11);
    expect(html).toContain("Ver os 11 ativos");
    expect(html.match(/hidden print:flex/g)).toHaveLength(3);
    expect(html).toContain("ZZZ10");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { OriginSummary } from "@/lib/income-origin";

import { SubscriptionNote } from "./subscription-note";

const summary: OriginSummary = {
  normal: { total: "30.00", share: "78.13" },
  subscription: { total: "8.40", share: "21.88" },
  codes: ["KNRI12", "KNRI13"],
};
const money = (value: string) => `R$ ${value}`;

function render(separated: boolean, hidden = false) {
  return renderToStaticMarkup(
    <SubscriptionNote
      summary={summary}
      money={money}
      hidden={hidden}
      separated={separated}
      onSeparate={() => undefined}
    />,
  );
}

describe("SubscriptionNote", () => {
  it("mostra o normal e a subscrição, com os códigos de onde veio", () => {
    const html = render(false);
    expect(html).toContain("Rendimento normal");
    expect(html).toContain("R$ 30.00");
    expect(html).toContain("Subscrição (KNRI12, KNRI13)");
    expect(html).toContain("R$ 8.40");
    expect(html).toContain("já está somada ao fundo");
  });

  it("oferece separar no gráfico, a menos que ele já esteja separado", () => {
    expect(render(false)).toContain("Separar no gráfico");
    expect(render(true)).not.toContain("Separar no gráfico");
  });

  it("usa as cores do gráfico e não depende só delas (o nome está escrito)", () => {
    const html = render(true);
    expect(html).toContain("bg-[var(--cat-1)]");
    expect(html).toContain("bg-[var(--cat-4)]");
    expect(html).toContain('aria-hidden="true"');
  });

  it("com os valores ocultos, a participação não aparece", () => {
    expect(render(true, true)).not.toContain("78");
  });
});

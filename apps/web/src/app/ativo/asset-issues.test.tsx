import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PortfolioIssue } from "@/lib/api";

import { AssetIssues } from "./asset-issues";

function mismatch(day: string, id: string, exDate: string | null): PortfolioIssue {
  return {
    kind: "income_quantity_mismatch",
    ticker: "AESB3",
    income_id: id,
    pay_date: day,
    ex_date: exDate,
    quantity: "411",
    held: "462",
    fingerprint: `income_quantity_mismatch|AESB3|${day}`,
  } as PortfolioIssue;
}

function render(items: PortfolioIssue[], hidden = false) {
  return renderToStaticMarkup(
    <AssetIssues
      ticker="AESB3"
      items={items}
      pricesChecked
      hidden={hidden}
      onShow={() => undefined}
      onFixed={async () => undefined}
    />,
  );
}

describe("AssetIssues: provento que não bate", () => {
  it("com um pagamento sem data com, deixa informar a data e lançar a venda que falta", () => {
    const html = render([mismatch("2022-09-30", "i1", null)]);
    expect(html).toContain("Informar a data com");
    expect(html).toContain("Lançar a venda que falta");
    expect(html).toContain("Está certo");
  });

  it("com vários pagamentos, não pede uma data só (cada um tem a sua)", () => {
    const html = render([mismatch("2022-09-30", "i1", null), mismatch("2022-10-31", "i2", null)]);
    expect(html).not.toContain("Informar a data com");
    expect(html).toContain("Lançar a venda que falta");
  });

  it("com a data com já guardada, não mostra o formulário", () => {
    const html = render([mismatch("2022-09-30", "i1", "2022-09-20")]);
    expect(html).not.toContain("Informar a data com");
  });

  it("com os valores ocultos, não mostra o formulário", () => {
    expect(render([mismatch("2022-09-30", "i1", null)], true)).not.toContain("Informar a data com");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { RecurringNote, SkipRecurringOption } from "./skip-recurring";

function option(matched: number, checked = true) {
  return renderToStaticMarkup(
    <SkipRecurringOption matched={matched} checked={checked} onChange={() => {}} />,
  );
}

describe("SkipRecurringOption", () => {
  it("shows nothing when no line looks like a recurring entry", () => {
    expect(option(0)).toBe("");
  });

  it("asks in the singular for one line", () => {
    const html = option(1);
    expect(html).toContain(
      "Deixar de fora 1 linha que parece já lançada por você, por um recorrente ou por outro arquivo",
    );
    expect(html).toContain('type="checkbox"');
    expect(html).toContain('checked=""');
  });

  it("asks in the plural for several lines", () => {
    expect(option(3)).toContain(
      "Deixar de fora 3 linhas que parecem já lançadas por você, por um recorrente ou por outro arquivo",
    );
  });

  it("says nothing about duplicates while the lines are left out", () => {
    const html = option(2, true);
    expect(html).not.toContain("em dobro");
    expect(html).not.toContain("aria-describedby");
  });

  it("warns that the line enters twice once unchecked, tied to the box", () => {
    const html = option(1, false);
    expect(html).not.toContain('checked=""');
    expect(html).toContain("a linha entra em dobro");
    const id = /aria-describedby="([^"]+)"/.exec(html)?.[1];
    expect(id).toBeTruthy();
    expect(html).toContain(`id="${id}"`);
  });

  it("uses the plural of the warning for several lines", () => {
    expect(option(2, false)).toContain("as linhas entram em dobro");
  });
});

describe("RecurringNote", () => {
  const match = { description: "Aluguel", posted_on: "2026-12-05", amount: "-1500.00" };

  it("names the recurring entry with its amount and date", () => {
    const html = renderToStaticMarkup(
      <RecurringNote match={match} currency="BRL" hidden={false} />,
    );
    expect(html).toContain("Já está no app como «Aluguel»");
    expect(html).toContain("1.500,00");
    expect(html).toContain("05/12/2026");
  });

  it("hides the amount when values are hidden", () => {
    const html = renderToStaticMarkup(<RecurringNote match={match} currency="BRL" hidden />);
    expect(html).not.toContain("1.500,00");
    expect(html).toContain("«Aluguel»");
  });
});

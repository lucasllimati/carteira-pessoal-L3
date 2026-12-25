import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { IncompleteMonths, monthsText } from "./incomplete-months";

const month = (value: string, ...accounts: string[]) => ({ month: value, accounts });

describe("IncompleteMonths", () => {
  it("names the months and each account once", () => {
    const html = renderToStaticMarkup(
      <IncompleteMonths
        months={[month("2026-10", "Inter"), month("2026-11", "Inter", "Nubank")]}
      />,
    );

    expect(html).toContain("(Inter, Nubank)");
    expect(html).toContain(monthsText([month("2026-10"), month("2026-11")]));
  });

  it("says nothing when every statement is whole", () => {
    expect(renderToStaticMarkup(<IncompleteMonths months={[]} />)).toBe("");
  });

  it("keeps the latest three and counts the others", () => {
    const five = ["07", "08", "09", "10", "11"].map((m) => month(`2026-${m}`));

    expect(monthsText(five)).toMatch(/ e mais 2 meses$/);
    expect(monthsText(five.slice(-1))).not.toContain(" e ");
  });
});

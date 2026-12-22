import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { SkipRecurringOption } from "./skip-recurring";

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
    expect(html).toContain("Deixar de fora 1 linha que parece já lançada por um recorrente");
    expect(html).toContain('type="checkbox"');
    expect(html).toContain('checked=""');
  });

  it("asks in the plural for several lines", () => {
    expect(option(3)).toContain("Deixar de fora 3 linhas que parecem já lançadas por recorrentes");
  });

  it("is unchecked when the person chose to import anyway, and says the line enters twice", () => {
    const html = option(2, false);
    expect(html).not.toContain('checked=""');
    expect(html).toContain("a linha entra em dobro");
  });
});

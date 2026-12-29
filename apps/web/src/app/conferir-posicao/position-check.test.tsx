import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CheckResult } from "./position-check";

const different = [
  { ticker: "BBAS3", there: 40, here: 37 },
  { ticker: "PETR4", there: 11, here: 0 },
];
const html = (items = different, hidden = false) =>
  renderToStaticMarkup(<CheckResult same={2} different={items} hidden={hidden} />);

describe("conferir posição com a B3", () => {
  it("mostra os dois lados e o que pode ser", () => {
    const text = html();
    for (const part of ["2 ativos diferentes", "BBAS3", "40", "37", "Falta uma compra"]) {
      expect(text).toContain(part);
    }
  });

  it("diz quando está tudo igual, e esconde as quantidades", () => {
    expect(html([])).toContain("Tudo igual");
    expect(html(different, true)).not.toMatch(/>(40|37|11)</);
  });
});

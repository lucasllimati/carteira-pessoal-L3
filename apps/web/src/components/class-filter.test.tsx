import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ClassFilter } from "./class-filter";

const STOCKS = { asset_class: "acoes" } as const;
const FUNDS = { asset_class: "fiis" } as const;
const render = (classes: Parameters<typeof ClassFilter>[0]["classes"], value: string | null) =>
  renderToStaticMarkup(<ClassFilter classes={classes} value={value} onChange={() => undefined} />);

describe("ClassFilter", () => {
  it("oferece todas e cada classe", () => {
    const html = render([STOCKS, FUNDS], null);
    for (const text of ["Todas", "Ações", "FIIs"]) expect(html).toContain(text);
  });

  it("some quando não há o que escolher", () => {
    expect(render([STOCKS], null)).toBe("");
    expect(render([STOCKS], "acoes")).toContain("Todas");
  });
});

import { describe, expect, it } from "vitest";

import { PAGE_SIZE, firstPage, limitFor, remaining, showMore } from "./paging";

describe("paging", () => {
  it("começa na primeira página do escopo", () => {
    expect(firstPage("2026-12").limit).toBe(PAGE_SIZE);
    expect(limitFor(firstPage("2026-12"), "2026-12")).toBe(PAGE_SIZE);
  });

  it("cada 'mostrar mais' soma uma página", () => {
    const once = showMore(firstPage("a"), "a");
    expect(limitFor(once, "a")).toBe(PAGE_SIZE * 2);
    expect(limitFor(showMore(once, "a"), "a")).toBe(PAGE_SIZE * 3);
  });

  it("mudar o escopo volta à primeira página, sem estado velho", () => {
    const grown = showMore(showMore(firstPage("a"), "a"), "a");
    expect(limitFor(grown, "b")).toBe(PAGE_SIZE);
    // e crescer no escopo novo parte da primeira página, não do limite antigo
    expect(limitFor(showMore(grown, "b"), "b")).toBe(PAGE_SIZE * 2);
  });

  it("aceita outro tamanho de página", () => {
    expect(limitFor(showMore(firstPage("a", 10), "a", 10), "a", 10)).toBe(20);
  });

  it("conta o que ainda está escondido, nunca abaixo de zero", () => {
    expect(remaining(120, 50)).toBe(70);
    expect(remaining(30, 50)).toBe(0);
    expect(remaining(50, 50)).toBe(0);
  });
});

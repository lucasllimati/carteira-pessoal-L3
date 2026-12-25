import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { StaleQuoteNote } from "./stale-quotes";

describe("StaleQuoteNote", () => {
  it("says the day of a stopped quote, which comes from the API with the time", () => {
    const html = renderToStaticMarkup(<StaleQuoteNote quotedOn="2026-01-05T21:00:00Z" />);

    expect(html).toContain("Cotação parada em 05/01/2026");
  });

  it("says nothing without a quote or with a recent one", () => {
    expect(renderToStaticMarkup(<StaleQuoteNote quotedOn={null} />)).toBe("");
    expect(renderToStaticMarkup(<StaleQuoteNote quotedOn={new Date().toISOString()} />)).toBe("");
  });
});

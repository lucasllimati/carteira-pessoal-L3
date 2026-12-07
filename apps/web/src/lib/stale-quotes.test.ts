import { describe, expect, it } from "vitest";

import type { Position } from "./api";
import { staleQuotes } from "./stale-quotes";

function position(ticker: string, quoteAsOf: string | null): Position {
  return { ticker, quote_as_of: quoteAsOf } as Position;
}

describe("staleQuotes", () => {
  const today = "2026-12-07";

  it("keeps only quotes older than seven days", () => {
    const result = staleQuotes(
      [
        position("FRESH3", "2026-12-04T21:00:00Z"),
        position("EDGE3", "2026-11-30T21:00:00Z"),
        position("OLD3", "2026-11-29T21:00:00Z"),
      ],
      today,
    );
    expect(result.map((p) => p.ticker)).toEqual(["OLD3"]);
  });

  it("ignores positions without any quote", () => {
    expect(staleQuotes([position("NONE3", null)], today)).toEqual([]);
  });
});

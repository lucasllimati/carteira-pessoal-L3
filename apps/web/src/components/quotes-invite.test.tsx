import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { QUOTES_BUTTON, QUOTES_LOADING, QUOTES_PRIVACY, QuotesInviteView } from "./quotes-invite";

function render(loading: boolean) {
  return renderToStaticMarkup(
    createElement(QuotesInviteView, {
      reason: "Ligue as cotações para ver quanto a bolsa rendeu.",
      loading,
      onEnable: () => {},
    }),
  );
}

describe("QuotesInviteView", () => {
  it("always shows what is shared with the quote provider", () => {
    const html = render(false);
    expect(html).toContain("Ligue as cotações para ver quanto a bolsa rendeu.");
    expect(html).toContain(QUOTES_PRIVACY);
    expect(html).toContain(QUOTES_BUTTON);
  });

  it("disables the button while quotes load", () => {
    const html = render(true);
    expect(html).toContain(QUOTES_LOADING);
    expect(html).toContain("disabled");
  });
});

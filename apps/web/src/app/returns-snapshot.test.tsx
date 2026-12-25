import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { WhyItDiffers } from "./returns-snapshot";

describe("WhyItDiffers", () => {
  it("names each reason the two results do not match", () => {
    const html = renderToStaticMarkup(<WhyItDiffers />);

    for (const reason of ["já vendeu", "primeiro dia", "Bonificação", "dólar"]) {
      expect(html).toContain(reason);
    }
  });
});

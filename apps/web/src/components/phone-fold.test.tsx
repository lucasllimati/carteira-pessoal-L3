import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { PhoneFold } from "./phone-fold";

describe("PhoneFold", () => {
  it("começa recolhido no celular, e o conteúdo continua na página", () => {
    const html = renderToStaticMarkup(
      <PhoneFold title="Histórico" hint="Mês a mês">
        <p>conteúdo</p>
      </PhoneFold>,
    );
    expect(html).toContain('aria-expanded="false"');
    expect(html).toContain("max-md:hidden");
    expect(html).toContain("conteúdo");
  });
});

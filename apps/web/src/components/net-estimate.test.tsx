import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { NetEstimateRow } from "./net-estimate";

describe("NetEstimateRow", () => {
  it("mostra o líquido com o IR e, se houver, o IOF", () => {
    const html = renderToStaticMarkup(
      <dl>
        <NetEstimateRow
          label="Líquido estimado hoje"
          net={{ iof: "6.60", income_tax: "0.76", net: "1002.64" }}
          currency="BRL"
          hidden={false}
        />
      </dl>,
    );
    expect(html).toContain("Líquido estimado hoje");
    expect(html).toMatch(/R\$\s1\.002,64/);
    expect(html).toMatch(/IR R\$\s0,76/);
    expect(html).toMatch(/IOF R\$\s6,60/);
  });

  it("sem IOF, não fala dele; com valores ocultos, nada aparece", () => {
    const net = { iof: "0.00", income_tax: "20.00", net: "1080.00" };
    const html = renderToStaticMarkup(
      <dl>
        <NetEstimateRow label="No vencimento" net={net} currency="BRL" hidden={false} />
      </dl>,
    );
    expect(html).not.toContain("IOF");
    const off = renderToStaticMarkup(
      <dl>
        <NetEstimateRow label="No vencimento" net={net} currency="BRL" hidden />
      </dl>,
    );
    expect(off).not.toContain("1.080,00");
    expect(off).not.toContain("20,00");
  });
});

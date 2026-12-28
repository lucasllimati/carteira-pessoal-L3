import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Statement } from "./people-statement";

const data = {
  other_currency: 1,
  people: [
    {
      who: "Bia",
      spent: "150.00",
      paid: "50.00",
      owed: "100.00",
      credit: "0.00",
      lines: [
        { on: "2026-11-05", kind: "paid" as const, amount: "50.00", entry: null, note: null },
        { on: "2026-11-02", kind: "spent" as const, amount: "150.00", entry: null, note: "Show" },
      ],
    },
  ],
};

describe("extrato por pessoa", () => {
  it("mostra gastou, pagou, falta e cada linha", () => {
    const html = renderToStaticMarkup(<Statement data={data} hidden={false} />);
    for (const text of ["Bia", "150,00", "100,00", "Show", "Pagamento", "Imprimir"]) {
      expect(html).toContain(text);
    }
    expect(html).toContain("1 gasto em outra moeda também fica");
  });

  it("com valores ocultos não mostra nenhum valor", () => {
    const html = renderToStaticMarkup(<Statement data={data} hidden />);
    expect(html).not.toMatch(/150,00|50,00|100,00/);
  });

  it("sem ninguém, diz como começar", () => {
    const html = renderToStaticMarkup(
      <Statement data={{ people: [], other_currency: 0 }} hidden={false} />,
    );
    expect(html).toContain("Dividir com pessoas");
    expect(html).not.toContain("Imprimir");
  });
});

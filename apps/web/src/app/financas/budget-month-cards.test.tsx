import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { MonthCards } from "./budget-month-cards";

function render(props: Partial<Parameters<typeof MonthCards>[0]> = {}) {
  return renderToStaticMarkup(
    <MonthCards income="5000.00" spent="3750.00" hidden={false} current={false} {...props} />,
  );
}

describe("MonthCards", () => {
  it("mostra a receita, o gasto e o que sobrou com a parte da receita", () => {
    const html = render();
    expect(html).toContain("Receita do mês");
    expect(html).toContain("Gasto do mês");
    expect(html).toContain("Sobrou no mês");
    expect(html).toContain("25,00% da receita");
    expect(html).not.toContain("text-loss");
  });

  it("diz que faltou, sem sinal e em destaque", () => {
    const html = render({ income: "1000.00", spent: "1250.00" });
    expect(html).toContain("Faltou no mês");
    expect(html).toContain("text-loss");
    expect(html).not.toMatch(/-\s?R\$|R\$\s?-/);
  });

  it("no mês de hoje o mês ainda não fechou", () => {
    expect(render({ current: true })).toContain("Sobrou até hoje");
    expect(render({ current: true, income: "10.00", spent: "20.00" })).toContain("Faltou até hoje");
  });

  it("sem receita explica em vez de mostrar porcentagem", () => {
    const html = render({ income: "0.00", spent: "80.00" });
    expect(html).toContain("Sem receita neste mês ainda");
    expect(html).not.toContain("da receita");
  });

  it("com os valores ocultos não mostra reais, porcentagem nem destaque", () => {
    const html = render({ hidden: true, income: "1000.00", spent: "1250.00" });
    expect(html).not.toMatch(/\d\.\d{3}|\d,\d{2}/);
    expect(html).not.toContain("da receita");
    expect(html).not.toContain("text-loss");
    expect(html).toContain("Faltou no mês");
  });
});

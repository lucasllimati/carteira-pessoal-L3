import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { FundAlertList } from "./fund-alerts-card";

describe("FundAlertList", () => {
  it("mostra o fundo, o assunto e os cortes usados", () => {
    const html = renderToStaticMarkup(
      <FundAlertList
        alerts={[{ ticker: "ZZZZ11", kind: "vacancy", title: "Mais área vaga", detail: "De 7%." }]}
      />,
    );
    expect(html).toContain("ZZZZ11");
    expect(html).toContain("Mais área vaga");
    expect(html).toContain("Não é recomendação");
  });

  it("diz quando não há nada", () => {
    expect(renderToStaticMarkup(<FundAlertList alerts={[]} />)).toContain("Nenhum aviso");
  });
});

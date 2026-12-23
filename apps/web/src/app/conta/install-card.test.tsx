import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { INSTALL_STEPS, InstallSteps } from "./install-card";

describe("InstallSteps", () => {
  it("explica a instalação no iPhone, no Android e no computador", () => {
    const html = renderToStaticMarkup(<InstallSteps secure />);

    expect(html).toContain("Instalar no celular");
    expect(html).toContain("iPhone ou iPad");
    expect(html).toContain("Adicionar à Tela de Início");
    expect(html).toContain("Android");
    expect(html).toContain("Instalar app");
    expect(html).toContain("Computador");
    expect(INSTALL_STEPS.map((item) => item.device)).toEqual([
      "iPhone ou iPad",
      "Android",
      "Computador",
    ]);
  });

  it("só avisa do endereço quando a página não foi aberta por https", () => {
    expect(renderToStaticMarkup(<InstallSteps secure />)).not.toContain("sem https");

    const html = renderToStaticMarkup(<InstallSteps secure={false} />);
    expect(html).toContain("sem https");
    expect(html).toContain("quem cuida do app");
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import { WorkHoursOption } from "./work-hours";

vi.mock("@/components/portfolio-provider", () => ({
  usePortfolio: () => ({ session: { kind: "anonymous" } }),
}));

const text = (props: Partial<Parameters<typeof WorkHoursOption>[0]> = {}) =>
  renderToStaticMarkup(
    <WorkHoursOption
      hours={null}
      income="5190.00"
      months={3}
      hidden={false}
      onChange={() => undefined}
      {...props}
    />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("opção de ver em horas de trabalho", () => {
  it("começa desligada e explica de onde sai a conta", () => {
    const shown = text();

    expect(shown).toContain("Ver em horas de trabalho");
    expect(shown).toContain("receita média de R$ 5.190,00 por mês (3 meses fechados)");
    expect(shown).toContain("As horas ficam só neste navegador.");
    expect(shown).not.toContain("Parar de mostrar");
    expect(shown).not.toContain("Uma hora do seu trabalho");
  });

  it("ligada, diz quanto vale a hora e deixa mudar ou desligar", () => {
    const shown = text({ hours: 173, months: 1 });

    expect(shown).toContain("Mudar as horas de trabalho");
    expect(shown).toContain("(1 mês fechado)");
    expect(shown).toContain("Uma hora do seu trabalho vale R$ 30,00.");
    expect(shown).toContain("Parar de mostrar");
  });

  it("com os valores ocultos não mostra a renda", () => {
    expect(text({ hours: 173, hidden: true })).not.toContain("R$");
  });
});

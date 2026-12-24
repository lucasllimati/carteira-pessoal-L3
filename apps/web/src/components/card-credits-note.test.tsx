import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { CardCreditsNote } from "./finance-month";

const text = (node: React.ReactNode) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, "")
    .replace(/\u00a0/g, " ");

const credit = (total: string, count: number, currency: "BRL" | "USD" = "BRL") => ({
  currency,
  total,
  count,
});

describe("CardCreditsNote", () => {
  it("diz quanto ficou fora da conta e o que fazer em cada caso", () => {
    const html = text(<CardCreditsNote credits={[credit("20.00", 1)]} hidden={false} />);
    expect(html).toContain(
      "Fora da conta: R$ 20,00 que entraram no cartão sem categoria (1 lançamento).",
    );
    expect(html).toContain("escolha a categoria da compra e ele abate o gasto");
    expect(html).toContain("pode deixar assim");
  });

  it("soma os lançamentos das moedas e respeita os valores ocultos", () => {
    const credits = [credit("20.00", 1), credit("5.00", 2, "USD")];
    expect(text(<CardCreditsNote credits={credits} hidden={false} />)).toContain("(3 lançamentos)");
    expect(text(<CardCreditsNote credits={credits} hidden={true} />)).not.toContain("20,00");
  });

  it("some quando não há nada para conferir", () => {
    expect(text(<CardCreditsNote credits={[]} hidden={false} />)).toBe("");
  });
});

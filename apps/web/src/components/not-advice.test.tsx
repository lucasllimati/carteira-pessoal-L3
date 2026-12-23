import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Tags } from "@/app/analise/tags";

import { NotAdvice } from "./not-advice";

describe("NotAdvice", () => {
  it("diz que a lista só repete os números da pessoa e quem decide é ela", () => {
    const html = renderToStaticMarkup(<NotAdvice />);

    expect(html).toContain("Não é recomendação de compra");
    expect(html).toContain("metas, preço teto e limites");
    expect(html).toContain("Quem decide é você.");
  });

  it("aceita uma classe extra sem perder as de texto discreto", () => {
    const html = renderToStaticMarkup(<NotAdvice className="mt-2" />);

    expect(html).toContain("text-muted text-xs mt-2");
  });
});

describe("Tags: preço médio neutro, teto com cor", () => {
  it("as etiquetas do preço médio falam em o que você pagou e não levam a cor de oportunidade", () => {
    const html = renderToStaticMarkup(<Tags tags={["below_average", "near_average"]} />);

    expect(html).toContain("abaixo do que você pagou");
    expect(html).toContain("perto do que você pagou");
    expect(html).not.toContain("bg-brand");
    expect(html).not.toContain("bg-warn");
  });

  it("só o teto, que é decisão da pessoa, leva cor", () => {
    const html = renderToStaticMarkup(<Tags tags={["below_ceiling", "above_ceiling"]} />);

    expect(html).toContain("bg-brand/10 text-brand");
    expect(html).toContain("bg-warn-bg text-warn-ink");
  });

  it("sem etiquetas, não desenha nada", () => {
    expect(renderToStaticMarkup(<Tags tags={[]} />)).toBe("");
  });
});

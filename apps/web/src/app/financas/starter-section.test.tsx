import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { StarterItem } from "@/lib/api";

import { StarterForm } from "./starter-section";

const item = (category: string, name: string, extra: Partial<StarterItem> = {}): StarterItem => ({
  kind: "expense",
  category,
  name,
  is_fixed: false,
  has_category: true,
  owned: false,
  ...extra,
});

describe("escolher as subcategorias prontas", () => {
  it("diz o que já tem, o que cria categoria nova e quantas serão criadas", () => {
    const html = renderToStaticMarkup(
      <StarterForm
        items={[
          item("Cuidados pessoais", "Cabeleireiro e barbeiro"),
          item("Cuidados pessoais", "Higiene", { owned: true }),
          item("Filhos", "Mesada", { has_category: false }),
        ]}
        onSaved={async () => {}}
      />,
    );
    expect(html).toContain("Criar 1 subcategoria<");
    expect(html).toContain("já tem");
    expect(html).toContain("categoria nova");
  });
});

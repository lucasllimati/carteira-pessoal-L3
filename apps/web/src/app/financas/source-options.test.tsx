import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { FinanceTransaction } from "@/lib/api";

import { SourceOptions } from "./source-options";

it("separa a renda principal dos rendimentos, na ordem que veio", () => {
  const item = (id: string, description: string) =>
    ({
      id,
      description,
      title: null,
      posted_on: "2026-12-18",
      amount: "10.00",
    }) as FinanceTransaction;
  const shown = renderToStaticMarkup(
    <SourceOptions
      options={[item("a", "Rendimento de fundo"), item("b", "Salario")]}
      groups={[
        { kind: "main", ids: ["b"] },
        { kind: "yield", ids: ["a"] },
      ]}
      money={(value) => value}
    />,
  );
  expect(shown).toMatch(/Renda principal.*Salario.*Rendimentos \(em geral.*Rendimento de fundo/);
});

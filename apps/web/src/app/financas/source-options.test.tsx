import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import type { FinanceTransaction, SourceGroup } from "@/lib/api";

import { SourceSelect } from "./source-options";

const item = (id: string, description: string) =>
  ({
    id,
    description,
    title: null,
    posted_on: "2026-12-18",
    amount: "10.00",
  }) as FinanceTransaction;
const show = (options: FinanceTransaction[], groups: SourceGroup[], value = "") =>
  renderToStaticMarkup(
    <SourceSelect
      label="Foi pago com"
      value={value}
      busy={false}
      options={options}
      groups={groups}
      using={[]}
      money={(amount) => amount}
      onChoose={async () => undefined}
    />,
  );

it("separa a renda principal dos rendimentos, na ordem que veio", () => {
  const shown = show(
    [item("a", "Rendimento de fundo"), item("b", "Salario")],
    [
      { kind: "main", ids: ["b"] },
      { kind: "yield", ids: ["a"] },
    ],
  );
  expect(shown).toMatch(/Renda principal.*Salario.*Rendimentos \(em geral.*Rendimento de fundo/);
  expect(shown).not.toContain("Mostrar todas");
});

it("a lista comprida abre curta, com a escolha atual e o botão para ver todas", () => {
  const yields = Array.from({ length: 12 }, (_, i) => item(`y${i}`, `Rendimento ${i} fim`));
  const shown = show(
    [item("b", "Salario"), ...yields],
    [
      { kind: "main", ids: ["b"] },
      { kind: "yield", ids: yields.map(({ id }) => id) },
    ],
    "y7",
  );
  expect(shown.match(/<option/g)).toHaveLength(3); // automático, salário e a escolhida
  expect(shown).toContain("Rendimento 7 fim");
  expect(shown).toContain("Mostrar todas as 13 entradas na lista");
});

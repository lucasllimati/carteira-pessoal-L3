import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";

import { ClearLinksForm } from "./clear-links";

const html = (found: { refund: number; transfer: number; money: number; checked: number }) =>
  renderToStaticMarkup(<ClearLinksForm month="2026-12" found={found} onDone={async () => {}} />);

it("já vem com os vínculos marcados, e a marca de conferido fica de fora", () => {
  const page = html({ refund: 3, transfer: 2, money: 0, checked: 9 });
  expect(page).toContain("Limpar 5<");
  expect(page.match(/checked=""/g)).toHaveLength(2);
  expect(page).toContain("subcategoria, etiquetas");
});

it("sem vínculo no mês, só diz isso", () => {
  expect(html({ refund: 0, transfer: 0, money: 0, checked: 0 })).not.toContain("<button");
});

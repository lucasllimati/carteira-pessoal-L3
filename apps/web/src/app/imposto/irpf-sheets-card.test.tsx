import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { IrpfSheet } from "@/lib/irpf-sheets";

import { SheetRow } from "./irpf-sheets-card";

const SHEET: IrpfSheet = {
  key: "bens",
  title: "Bens e Direitos",
  path: ["Bens e Direitos", "Novo"],
  detail: "2 ativos",
  totals: [{ label: "Em 31/12/2026", value: "1234.00" }],
  copy: "x",
  href: "#bens",
  empty: false,
};
const render = (sheet: Partial<IrpfSheet> = {}, hidden = false, filled = true) =>
  renderToStaticMarkup(
    <SheetRow sheet={{ ...SHEET, ...sheet }} filled={filled} hidden={hidden} onToggle={vi.fn()} />,
  );

describe("SheetRow", () => {
  it("traz o caminho, o subtotal, copiar e a marca", () => {
    const html = render();
    expect(html).toContain("Caminho no programa");
    expect(html).toContain("1.234,00");
    expect(html).toContain("Copiar a ficha Bens e Direitos");
    expect(html).toContain('checked=""');
  });
  it("com os valores ocultos, sem valor nem copiar", () => {
    const html = render({}, true);
    expect(html).not.toContain("1.234,00");
    expect(html).not.toContain("Copiar a ficha");
  });
  it("ficha vazia só diz que não há nada", () => {
    const html = render({ empty: true, detail: "Nenhum ativo da bolsa" });
    expect(html).toContain("Nenhum ativo da bolsa");
    expect(html).not.toContain("Preenchida");
  });
});

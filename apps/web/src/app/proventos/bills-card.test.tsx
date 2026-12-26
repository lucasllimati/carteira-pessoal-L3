import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { Bills } from "./bills-card";

const BILLS = [
  { id: "1", name: "Aluguel", amount: "1500.00" },
  { id: "2", name: "Internet", amount: "100.00" },
];
const text = (perMonth: string, hidden = false) =>
  renderToStaticMarkup(
    <Bills bills={BILLS} fixed perMonth={perMonth} hidden={hidden} />,
  ).replaceAll("\u00a0", " ");

describe("Bills", () => {
  it("diz quais contas já estão pagas e quanto falta na próxima", () => {
    expect(text("150.00")).toContain("Já pagam 1 de 2 contas");
    expect(text("150.00")).toContain("faltam R$ 1.450,00");
    expect(text("10.00")).toContain("Ainda não pagam nenhuma conta inteira");
  });

  it("com os valores ocultos não diz nem quais contas estão pagas", () => {
    expect(text("150.00", true)).not.toMatch(/paga<|Já pagam|1\.500|faltam/);
  });
});

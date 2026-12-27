import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ConfirmProvider } from "@/components/confirm-dialog";
import type { Fgts } from "@/lib/api";

import { FgtsContent } from "./fgts-card";

const data: Fgts = {
  total: "1750.00",
  balances: [{ id: "1", employer: "Acme", on_date: "2026-06-30", balance: "1750.00" }],
};
const html = (value: Fgts, hidden = false) =>
  renderToStaticMarkup(
    <ConfirmProvider>
      <FgtsContent data={value} hidden={hidden} reload={async () => {}} />
    </ConfirmProvider>,
  );

describe("FgtsContent", () => {
  it("mostra o total e diz que fica fora do patrimônio", () => {
    const text = html(data);
    expect(text).toContain("1.750,00");
    expect(text).toContain("fora do patrimônio líquido");
  });

  it("sem saldo, explica e oferece informar", () => {
    const text = html({ total: "0.00", balances: [] });
    expect(text).toContain("Informar saldo");
    expect(text).not.toContain("0,00");
  });

  it("respeita valores escondidos", () => {
    expect(html(data, true)).not.toContain("1.750,00");
  });
});

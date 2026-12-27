import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Holding } from "@/lib/api";

import { FundQuote } from "./fund-quote";

const base = {
  fund: { cnpj: "00000000000191", quotas: "10.5" },
  current_value: "400.00",
  as_of: "2026-10-31",
} as Holding;
const html = (holding: Holding, quotes = true, hidden = false) =>
  renderToStaticMarkup(
    <FundQuote holding={holding} hidden={hidden} quotes={quotes} onSave={async () => {}} />,
  );
const fund_quote = { value: "479.70", quota: "45.6859154", base_date: "2026-11-03" };

describe("FundQuote", () => {
  it("mostra a conta e oferece usar como saldo", () => {
    const text = html({ ...base, fund_quote });
    expect(text).toContain("479,70");
    expect(text).toContain("Usar como saldo de 03/11/2026");
  });

  it("não oferece de novo o que já é o saldo", () => {
    const text = html({
      ...base,
      fund_quote,
      as_of: "2026-11-03",
      current_value: "479.70",
    });
    expect(text).toContain("Já é o saldo informado");
    expect(text).not.toContain("Usar como saldo");
  });

  it("esconde o valor e as cotas", () => {
    const text = html({ ...base, fund_quote }, true, true);
    expect(text).not.toContain("479,70");
    expect(text).not.toContain("10,5");
  });

  it("sem cota, diz o que fazer", () => {
    expect(html(base, false)).toContain("Ligue as cotações");
    expect(html(base)).toContain("não tem cota para este CNPJ");
  });
});

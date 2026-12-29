import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Conversion, DollarAccount } from "@/lib/api";

import { AccountReport } from "./exterior-view";

const ITEM: Conversion = {
  id: "c1",
  converted_on: "2025-03-10",
  side: "buy",
  brl: "5600.00",
  usd: "1000.00",
  iof: "60.00",
  fee: "50.00",
  institution: "Nomad",
  entry_id: null,
  paid_rate: "5.6000",
  official_rate: "5.4000",
  cost: "200.00",
  spread: "90.00",
};
const ACCOUNT: DollarAccount = {
  conversions: [ITEM],
  balance_usd: "607.00",
  missing_usd: "0.00",
  invested_usd: "500.00",
  without_price: 0,
  income_usd: "7.00",
  withheld_brl: "18.00",
  tax_brl: "165.00",
  rate: "5.5000",
  rate_date: "2026-12-04",
  result: {
    put_in: "5600.00",
    worth: "6088.50",
    total: "488.50",
    asset: "588.50",
    dollar: "100.00",
    costs: "200.00",
  },
  other_dollars: false,
  quotes_requested: true,
  points: [],
};

function render(account: DollarAccount, hidden = false) {
  const none = () => undefined;
  return renderToStaticMarkup(
    <AccountReport
      account={account}
      hidden={hidden}
      onEdit={none}
      onRemove={none}
      onLink={none}
      onUnlink={none}
    />,
  ).replace(/\u00a0/g, " ");
}

describe("AccountReport", () => {
  it("mostra o custo de cada conversão e o ganho de verdade", () => {
    const html = render(ACCOUNT);
    expect(html).toContain("Custou a mais R$ 200,00: IOF R$ 60,00, taxa R$ 50,00, câmbio R$ 90,00");
    expect(html).toContain("Você colocou R$ 5.600,00 e hoje tem R$ 6.088,50");
    expect(html).toContain("oficial de 04/12/2026: R$ 5,5000");
  });

  it("sem todas as conversões, diz quanto falta em vez de um resultado errado", () => {
    const html = render({ ...ACCOUNT, missing_usd: "600.00", result: null });
    expect(html).toContain("Faltam conversões");
    expect(html).not.toContain("Ganho de verdade");
  });

  it("a que saiu melhor que o oficial não vira custo negativo", () => {
    const html = render({ ...ACCOUNT, conversions: [{ ...ITEM, cost: "-30.00" }] });
    expect(html).toContain("Saiu melhor que o oficial em R$ 30,00");
  });

  it("com os valores ocultos, nada da pessoa aparece", () => {
    const html = render(ACCOUNT, true);
    for (const value of ["5.600", "5,6000", "607", "488", "165,00"]) {
      expect(html).not.toContain(value);
    }
  });

  it("vazia, explica por onde começar", () => {
    expect(render({ ...ACCOUNT, conversions: [] })).toContain("Comece pela primeira conversão");
  });
});

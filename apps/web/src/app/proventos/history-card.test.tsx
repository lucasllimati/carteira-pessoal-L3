import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { IncomeEventItem } from "@/lib/api";

import { HistoryCard } from "./history-card";

vi.mock("@/components/portfolio-provider", () => ({
  usePortfolio: () => ({ data: { positions: [], custom_classes: [] } }),
}));

const event = (pay_date: string, ticker: string, amount: string): IncomeEventItem => ({
  id: `${pay_date}${ticker}`,
  pay_date,
  ex_date: null,
  ticker,
  kind: ticker.endsWith("11") ? "rendimento" : "dividendo",
  amount,
  quantity: null,
  currency: "BRL",
  source: "manual",
  gross_amount: null,
  per_share: null,
  per_unit: null,
  reimbursement: false,
  import_file_name: null,
  created_at: "2026-01-01T00:00:00Z",
  edited_at: null,
});
const ticker = (name: string, class_key: string) => ({
  ticker: name,
  currency: "BRL" as const,
  last_12_months: "0.00",
  total: "0.00",
  current_12_months: "0.00",
  yield_on_cost: null,
  class_key,
});

const markup = (hidden = false) =>
  renderToStaticMarkup(
    <HistoryCard
      events={[
        event("2025-02-10", "ITSA4", "40.00"),
        event("2026-01-10", "HGLG11", "50.00"),
        event("2026-02-10", "ITSA4", "60.00"),
        event("2026-04-10", "ITSA4", "30.00"),
      ]}
      announced={[]}
      outlook={[]}
      tickers={[ticker("ITSA4", "acoes"), ticker("HGLG11", "fiis")]}
      currency="BRL"
      hidden={hidden}
      today="2026-03-15"
    />,
  );

describe("HistoryCard", () => {
  it("começa pelo recebido, um ano por linha, com total e média", () => {
    const html = markup();
    const row = html.slice(html.indexOf(">2026</th>")).split("</tr>")[0];
    expect(row).toContain("110,00");
    expect(row).toContain("55,00"); // janeiro e fevereiro
    expect(html).not.toContain("Abr: R$"); // o previsto fica de fora
  });

  it("cada mês é um botão que diz o ano, o mês e o valor", () => {
    expect(markup()).toMatch(/aria-label="2026, Fev: R\$\s60,00"/);
  });

  it("compara com o ano anterior e resume os últimos pagamentos", () => {
    const html = markup();
    expect(html).toContain("+50,00%"); // fevereiro: 60 contra 40
    expect(html).toContain("Últimos 12 pagamentos de cada ativo");
  });

  it("com os valores ocultos, nenhum número aparece", () => {
    expect(markup(true)).not.toMatch(/\d,\d\d/);
  });
});

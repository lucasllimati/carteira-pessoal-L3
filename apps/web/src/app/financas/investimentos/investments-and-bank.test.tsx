import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { FinanceTransaction, InvestmentMatches } from "@/lib/api";

vi.mock("../finance-view", () => ({ MonthNav: () => null }));

import { MatchesReport } from "./investments-and-bank";

const entry = {
  id: "e",
  description: "CREDITO B3",
  title: null,
  posted_on: "2026-11-11",
  amount: "12.34",
  reconciled: false,
  tags: [],
} as unknown as FinanceTransaction;

const data: InvestmentMatches = {
  incomes: [
    { ticker: "ITSA4", pay_date: "2026-11-10", amount: "12.34", estimated: false, entry },
    { ticker: "MXRF11", pay_date: "2026-11-14", amount: "5.00", estimated: true, entry: null },
  ],
  darfs: [
    { period: "2026-10", amount: "80.00", due_date: "2026-11-30", paid_on: null, entry: null },
  ],
  invested: "400.00",
  sent: "500.00",
  sent_entries: [],
  to_confirm: [],
};
const html = (hidden: boolean) =>
  renderToStaticMarkup(
    <MatchesReport
      data={data}
      month="2026-11"
      today="2026-11-28"
      hidden={hidden}
      busy={false}
      onAccept={() => {}}
    />,
  );

describe("investimentos e banco", () => {
  it("mostra o achado com o OK e o que não apareceu", () => {
    const text = html(false);
    for (const part of [
      "Confirmar 1 achado",
      "Achado no banco",
      "É este",
      "Não apareceu nas suas contas",
      "estimado",
      "Sem saída com esse valor",
      "500,00",
      "400,00",
    ]) {
      expect(text).toContain(part);
    }
  });

  it("com valores ocultos não mostra nenhum valor", () => {
    expect(html(true)).not.toMatch(/12,34|5,00|80,00|500,00|400,00/);
  });
});

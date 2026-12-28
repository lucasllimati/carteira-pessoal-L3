import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { BudgetLine, FundingFlow } from "@/lib/api";
import { moneyPath } from "@/lib/money-path";

import { BudgetMoves } from "./budget-moves";
import { MoneyPathCard } from "./money-path-card";
import { NatureCard } from "./nature-card";
import { PaceCard } from "./pace-card";
import { Upcoming } from "./upcoming-invoices";
import { YearlyCosts } from "./yearly-costs-card";

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const nothing = vi.fn();
const paid = (target: "expense" | "left", amount: string): FundingFlow => ({
  source: "income",
  source_id: null,
  source_category_id: "s",
  target,
  target_id: null,
  target_category_id: target === "expense" ? "l" : null,
  amount,
  chosen: false,
});

describe("gráficos do mês", () => {
  it("o caminho escreve cada nome e valor; oculto, sem valor nem desenho", () => {
    const path = moneyPath(
      [paid("expense", "300.00"), paid("left", "700.00")],
      new Map([
        ["s", "Salário"],
        ["l", "Lazer"],
      ]),
    );
    if (!path) throw new Error("sem caminho");
    const card = (hidden: boolean) => (
      <MoneyPathCard path={path} hidden={hidden} onEntries={nothing} />
    );
    expect(text(card(false))).toMatch(
      /Salário R\$\s1\.000,00.*Lazer R\$\s300,00.*Ficou na conta R\$\s700,00/,
    );
    expect(renderToStaticMarkup(card(true))).not.toMatch(/<svg|300|700/);
  });

  it("o ritmo diz quanto a mais ou a menos; sem normal, some", () => {
    const pace = (normal: string | null) => ({
      months: 3,
      days: [
        { day: "2026-12-01", spent: "80.00", normal },
        { day: "2026-12-02", spent: null, normal },
      ],
    });
    expect(text(<PaceCard pace={pace("50.00")} hidden={false} />)).toMatch(
      /Você gastou R\$\s30,00 a mais que o normal.*média de 3 meses fechados/,
    );
    expect(text(<PaceCard pace={pace("50.00")} hidden />)).not.toMatch(/30,00|a mais/);
    expect(text(<PaceCard pace={pace(null)} hidden={false} />)).toBe("");
  });

  it("a natureza diz o essencial e a escolha, sem contar o pago por outra pessoa", () => {
    const natures = [
      { nature: "essential" as const, total: "75.00" },
      { nature: "lifestyle" as const, total: "25.00" },
      { nature: "owed" as const, total: "900.00" },
    ];
    const card = (hidden: boolean) =>
      text(<NatureCard natures={natures} hidden={hidden} onSetUp={nothing} />);
    expect(card(false)).toContain("75% do gasto é essencial, 25% é escolha");
    expect(card(false)).not.toContain("900");
    expect(card(true)).not.toMatch(/75|25/);
    const vague = [
      { nature: "essential" as const, total: "1.00" },
      { nature: null, total: "9.00" },
    ];
    expect(text(<NatureCard natures={vague} hidden={false} onSetUp={nothing} />)).toContain(
      "Falta dizer para que serve 90% do gasto",
    );
  });
});

it("as próximas faturas aparecem só quando há algo depois da atual", () => {
  const bill = (month: string, total: string) => ({
    month,
    due: `${month}-12`,
    purchases: "0.00",
    installments: total,
    total,
  });
  const shown = (total: string) =>
    text(
      <Upcoming
        items={[bill("2026-12", "9.00"), bill("2027-01", total)]}
        currency="BRL"
        hidden={false}
      />,
    );
  expect(shown("100.00")).toMatch(/A de 12\/01\/2027 já tem R\$\s100,00/);
  expect(shown("0.00")).toBe("");
});

it("assinaturas com o custo por ano e as outras à parte", () => {
  const row = (name: string, yearly: string, subscription: boolean) => ({
    key: name,
    name,
    amount: "30.00",
    every: 1,
    yearly,
    subscription,
    found: subscription,
  });
  const shown = text(
    <YearlyCosts
      rows={[row("Vídeo", "360.00", true), row("Aluguel", "12000.00", false)]}
      hidden={false}
    />,
  );
  expect(shown).toMatch(/Suas assinaturas custam R\$\s360,00 por ano/);
  expect(shown).toMatch(/achado no extrato.*Outras: 1 conta que se repete/);
});

it("remanejar: diz de onde e para onde; oculto, some", () => {
  const lines = [
    { category_id: "a", budget: "10.00", remaining: "-5.00", status: "over" },
    { category_id: "b", budget: "50.00", remaining: "50.00", status: "ok" },
  ] as BudgetLine[];
  const names = new Map([
    ["a", "Mercado"],
    ["b", "Lazer"],
  ]);
  const card = (hidden: boolean) =>
    text(
      <BudgetMoves month="2026-12" lines={lines} names={names} hidden={hidden} onSaved={nothing} />,
    );
  expect(card(false)).toMatch(/Tirar R\$\s5,00 de Lazer e pôr em Mercado/);
  expect(card(true)).toBe("");
});

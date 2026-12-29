import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { FundingFlow } from "@/lib/api";
import type { CategoryBar, FinanceCategory } from "@/lib/finance";

import { MoneyPathCard } from "./money-path-card";
import { bridgeSteps, MonthBridge } from "./month-bridge";
import { NormalView } from "./normal-card";

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\s+/g, " ");
const paid = (target: "expense" | "left", amount: string): FundingFlow => ({
  source: "income",
  source_id: null,
  source_category_id: "s",
  target,
  target_id: target === "expense" ? "1" : null,
  target_category_id: target === "expense" ? "l" : null,
  amount,
  chosen: false,
});
const bar = (label: string, total: string): CategoryBar => ({
  key: label,
  label,
  total,
  count: 1,
  width: 0,
});

describe("o caminho", () => {
  const card = (hidden: boolean, open = false) => (
    <MoneyPathCard
      data={{
        flows: [paid("expense", "300.00"), paid("left", "700.00")],
        transactions: [
          { id: "1", category_id: "l", subcategory_id: "c", parts: [], description: "Filme" },
        ] as never,
        categories: new Map([
          ["s", "Salário"],
          ["l", "Lazer"],
        ]),
        subcategories: new Map([["c", "Cinema"]]),
      }}
      start={open ? { to: "expense-l", wide: [] } : undefined}
      hidden={hidden}
      onEntries={vi.fn()}
    />
  );

  it("escreve cada nome, valor e parte; oculto, sem valor nem desenho", () => {
    expect(text(card(false))).toMatch(
      /Salário R\$\s1\.000,00 · 100%.*Lazer R\$\s300,00 · 30%.*Ficou na conta R\$\s700,00 · 70%/,
    );
    expect(renderToStaticMarkup(card(true))).not.toMatch(/<svg|300|700|30%/);
  });

  it("aberto, diz o que está aberto e leva aos lançamentos", () => {
    expect(text(card(false, true))).toMatch(/Tudo do mês.*Lazer.*Ver lançamentos.*Cinema/);
    expect(renderToStaticMarkup(card(false, true))).toContain('aria-expanded="true"');
  });
});

describe("a cascata", () => {
  it("cada gasto tira um pedaço, e a conta fecha", () => {
    const many = Array.from({ length: 9 }, (_, i) => bar(`C${i}`, "10.00"));
    const steps = bridgeSteps([bar("Salário", "100.00")], many);
    expect(steps.map((s) => [s.label, s.amount]).slice(-3)).toEqual([
      ["C5", "-10.00"],
      ["Outras 3", "-30.00"],
      ["Sobrou", "10.00"],
    ]);
    expect(bridgeSteps([], [bar("A", "5.00")]).at(-1)).toMatchObject({
      label: "Faltou",
      amount: "-5.00",
    });
  });

  it("oculta, não desenha", () => {
    expect(text(<MonthBridge income={[bar("S", "100.00")]} expense={[]} hidden />)).not.toContain(
      "100",
    );
  });
});

it("contra o normal, diz quanto a mais ou a menos; oculto, só os nomes", () => {
  const view = (hidden: boolean) =>
    text(
      <NormalView
        month="2026-01"
        categories={[{ id: "m", name: "Mercado" } as FinanceCategory]}
        hidden={hidden}
        onEntries={vi.fn()}
        history={{
          months: ["2025-12", "2026-01"],
          rows: [{ category_id: "m", values: ["100.00", "130.00"], total: "", average: "" }],
        }}
      />,
    );
  expect(view(false)).toMatch(/Mercado R\$\s130,00 · normal R\$\s100,00 · R\$\s30,00 a mais/);
  expect(view(true)).not.toMatch(/130|a mais/);
});

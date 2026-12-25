import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { Challenge } from "@/lib/challenges";
import type { FinanceCategory } from "@/lib/finance";

import { ChallengeList, NewChallenge } from "./month-challenges";

const CATEGORIES = [{ id: "food", name: "Delivery" }] as FinanceCategory[];
const OK: Challenge = {
  categoryId: "food",
  limit: "160.00",
  spent: "90.00",
  usual: "200.00",
  cut: "20",
  left: "70.00",
  over: null,
};
const OVER: Challenge = { ...OK, spent: "170.00", left: "0.00", over: "10.00" };

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

const list = (item: Challenge, today: string | null, hidden = false) =>
  text(<ChallengeList challenges={[item]} categories={CATEGORIES} today={today} hidden={hidden} />);

describe("desafios do mês", () => {
  it("em curso, diz quanto ainda cabe por dia", () => {
    const shown = list(OK, "2026-12-25");

    expect(shown).toContain("Delivery: 20% menos");
    expect(shown).toContain("Dentro do limite : cabem mais R$ 70,00, ou R$ 10,00 por dia (7 dias");
  });

  it("no mês fechado, diz se cumpriu", () => {
    expect(list(OK, null)).toContain("Cumprido : R$ 110,00 a menos do que o costume");
    expect(list(OVER, null)).toContain("Não deu desta vez : R$ 10,00 acima do limite");
    expect(list(OVER, "2026-12-25")).toContain("Passou do limite");
  });

  it("com os valores ocultos não conta a situação", () => {
    const shown = list(OVER, null, true);

    expect(shown).not.toMatch(/R\$ ?\d|%|Não deu|acima/);
    expect(shown).toContain("Situação oculta");
  });
});

describe("novo desafio", () => {
  const form = (budget: string | null) =>
    renderToStaticMarkup(
      <NewChallenge
        options={[{ categoryId: "food", usual: "200.00", budget }]}
        categories={CATEGORIES}
        onCreate={async () => {}}
      />,
    ).replace(/\u00a0/g, " ");

  it("mostra o limite antes de começar", () => {
    expect(form(null)).toContain("Limite de R$ 160,00 no mês. O costume é R$ 200,00");
  });

  it("não afrouxa o orçamento de todo mês", () => {
    expect(form("150.00")).toContain("já é menor ou igual a esse limite");
    expect(form("150.00")).toContain('disabled=""');
    expect(form("180.00")).not.toContain('disabled=""');
  });

  it("sem gastos anteriores, explica o que falta", () => {
    expect(
      text(<NewChallenge options={[]} categories={CATEGORIES} onCreate={async () => {}} />),
    ).toContain("é preciso ter gastos");
  });
});

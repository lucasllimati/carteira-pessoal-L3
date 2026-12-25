import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { LifestyleTrend, PeriodComparison, Rhythm } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";

import { LifestyleCard, nothingToCompare, NoTrends, RhythmCard, YearOverYear } from "./trends-tab";

const TREND: LifestyleTrend = {
  months: 6,
  first: "2026-06",
  last: "2026-11",
  income_before: "5000.00",
  income_now: "6000.00",
  expense_before: "4000.00",
  expense_now: "4700.00",
  verdict: "absorbed",
};
const PERIOD: PeriodComparison = {
  start: "2026-12-01",
  end: "2026-12-25",
  before_start: "2025-12-01",
  before_end: "2025-12-25",
  rows: [
    { kind: "expense", category_id: "m", now: "100.00", before: "60.00" },
    { kind: "expense", category_id: null, now: "0.00", before: "10.00" },
    { kind: "income", category_id: "s", now: "50.00", before: "0.00" },
  ],
};
const CATEGORIES = [
  { id: "m", name: "Mercado" },
  { id: "s", name: "Salário" },
] as FinanceCategory[];
const RHYTHM: Rhythm = {
  months: 3,
  weekdays: ["10.00", "0.00", "0.00", "0.00", "0.00", "80.00", "0.00"],
  days: Array.from({ length: 31 }, (_, i) => (i === 4 ? "50.00" : "0.00")),
};

const text = (node: React.ReactElement) =>
  renderToStaticMarkup(node)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

const compare = (period: PeriodComparison, hidden = false) => (
  <YearOverYear month={period} year={period} categories={CATEGORIES} hidden={hidden} />
);

describe("renda e estilo de vida", () => {
  it("diz quanto do aumento virou gasto e quanto sobrava", () => {
    const shown = text(<LifestyleCard trend={TREND} hidden={false} />);

    expect(shown).toContain("70% do aumento virou gasto");
    expect(shown).toContain("Sobrou R$ 1.000,00 R$ 1.300,00");
    expect(shown).toContain("os mesmos 6 meses do ano anterior");
  });

  it("não diz mais de 100% quando o gasto subiu mais que a renda", () => {
    const trend = { ...TREND, expense_now: "5500.00" };

    expect(text(<LifestyleCard trend={trend} hidden={false} />)).toContain(
      "o aumento não virou sobra",
    );
  });

  it("diz quando a renda caiu e se o gasto passou dela", () => {
    const down = { ...TREND, income_now: "4500.00", verdict: "income_down" as const };

    expect(text(<LifestyleCard trend={down} hidden={false} />)).toContain("o gasto está maior");
    expect(
      text(<LifestyleCard trend={{ ...down, expense_now: "4000.00" }} hidden={false} />),
    ).toContain("A renda caiu. Compare");
  });

  it("sem histórico, diz o que falta", () => {
    expect(text(<LifestyleCard trend={null} hidden={false} />)).toContain("faltam lançamentos");
  });
});

describe("contra o ano passado", () => {
  it("mostra a diferença por categoria, em palavras", () => {
    const shown = text(compare(PERIOD));

    expect(shown).toContain("Gastos: R$ 30,00 a mais (43%)");
    expect(shown).toContain("Mercado R$ 40,00 a mais (67%)");
    expect(shown).toContain("Sem categoria R$ 10,00 a menos (100%)");
    expect(shown).toContain("Salário R$ 50,00 a mais R$ 50,00 agora, R$ 0,00 antes");
  });

  it("sem nada no ano passado, não compara", () => {
    const rows = PERIOD.rows.map((r) => ({ ...r, before: "0.00" }));

    expect(text(compare({ ...PERIOD, rows }))).toContain("Sem lançamentos nesse período");
  });
});

describe("em que dias você gasta", () => {
  it("mostra a média da semana e do mês", () => {
    const shown = text(<RhythmCard rhythm={RHYTHM} hidden={false} />);

    expect(shown).toContain("Sábado R$ 80,00");
    expect(shown).toContain("R$ 50,00");
  });

  it("com pouco histórico, avisa", () => {
    expect(text(<RhythmCard rhythm={null} hidden={false} />)).toContain("pelo menos 3 meses");
  });
});

it("com os valores ocultos não mostra dinheiro, porcentagem, tom nem a leitura", () => {
  const all = (
    <>
      <LifestyleCard trend={TREND} hidden />
      {compare(PERIOD, true)}
      <RhythmCard rhythm={RHYTHM} hidden />
    </>
  );

  expect(text(all)).not.toMatch(/R\$ ?\d|%|a mais|a menos|virou gasto/);
  expect(renderToStaticMarkup(all)).not.toContain("color-mix");
});

describe("sem nada para comparar", () => {
  const blank = { ...PERIOD, rows: PERIOD.rows.map((r) => ({ ...r, before: "0.00" })) };
  const empty = { lifestyle: null, rhythm: null, month: blank, year: blank };

  it("mostra um convite só, em vez de quatro cartões vazios", () => {
    expect(nothingToCompare(empty, null)).toBe(true);
    expect(text(<NoTrends onOpen={() => {}} />)).toContain("Importar extratos antigos");
  });

  it("um só dado já abre a aba inteira", () => {
    expect(nothingToCompare({ ...empty, rhythm: RHYTHM }, null)).toBe(false);
    expect(nothingToCompare({ ...empty, year: PERIOD }, null)).toBe(false);
  });
});

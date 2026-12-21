import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { MonthBudgetGroups } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";

import { GroupsView } from "./budget-groups";

const category = (id: string, name: string, extra: Partial<FinanceCategory> = {}) => ({
  id,
  name,
  kind: "expense" as const,
  fallback: false,
  neutral: false,
  ...extra,
});
const categories: FinanceCategory[] = [
  category("mercado", "Mercado"),
  category("aluguel", "Aluguel"),
  category("cinema", "Cinema"),
  category("invest", "Aportes", { neutral: true }),
  { id: "salario", name: "Salário", kind: "income", fallback: false, neutral: false },
];

const data: MonthBudgetGroups = {
  month: "2026-12",
  income: "5000.00",
  allocated: "80.00",
  ungrouped: "150.00",
  groups: [
    {
      id: "g1",
      name: "Essenciais",
      percent: "50.00",
      category_ids: ["mercado", "aluguel"],
      target: "2500.00",
      spent: "2750.00",
      remaining: "-250.00",
      pct_used: "110.0",
      status: "over",
    },
    {
      id: "g2",
      name: "Lazer",
      percent: "30.00",
      category_ids: ["cinema"],
      target: "1500.00",
      spent: "300.00",
      remaining: "1200.00",
      pct_used: "20.0",
      status: "ok",
    },
  ],
};

function render(overrides: {
  data?: MonthBudgetGroups;
  hidden?: boolean;
  editing?: string | "new" | null;
}) {
  return renderToStaticMarkup(
    <GroupsView
      data={overrides.data ?? data}
      categories={categories}
      hidden={overrides.hidden ?? false}
      editing={overrides.editing ?? null}
      onEdit={() => undefined}
      onSaved={async () => undefined}
    />,
  );
}

describe("GroupsView", () => {
  it("mostra a receita, a soma das porcentagens e o gasto fora dos grupos", () => {
    const html = render({});
    expect(html).toContain("Receita do mês");
    expect(html).toContain("Soma dos grupos");
    expect(html).toContain("Gasto fora dos grupos");
    expect(html).toContain("Ainda dá para distribuir");
  });

  it("mostra cada grupo com a meta, o gasto, a situação e as categorias", () => {
    const html = render({});
    expect(html).toContain("Essenciais");
    expect(html).toContain("Lazer");
    expect(html).toContain("Estourou");
    expect(html).toContain("Dentro");
    expect(html).toContain("Categorias: Mercado, Aluguel.");
    expect(html).toContain("Categorias: Cinema.");
  });

  it("com os valores ocultos esconde reais e situação, mas não a porcentagem do plano", () => {
    const html = render({ hidden: true });
    expect(html).not.toContain("5.000");
    expect(html).not.toContain("Estourou");
    expect(html).toContain("Situação oculta");
    expect(html).toContain("da receita");
  });

  it("sem grupo explica como começar", () => {
    const html = render({ data: { ...data, groups: [], allocated: "0.00" } });
    expect(html).toContain("Nenhum grupo ainda");
    expect(html).toContain("Novo grupo");
  });

  it("sem receita no mês avisa que a meta vem quando entrar receita", () => {
    const html = render({
      data: {
        ...data,
        income: "0.00",
        groups: data.groups.map((g) => ({
          ...g,
          target: null,
          remaining: null,
          pct_used: null,
          status: "none" as const,
        })),
      },
    });
    expect(html).toContain("Sem receita neste mês ainda");
    expect(html).toContain("Ainda não entrou receita neste mês");
  });

  it("avisa quando a soma passa de 100%", () => {
    const html = render({ data: { ...data, allocated: "120.00" } });
    expect(html).toContain("passa de 100%");
  });

  it("o formulário de um grupo traz só categorias de gasto e avisa de onde elas saem", () => {
    const html = render({ editing: "g2" });
    expect(html).toContain('aria-label="Grupo Lazer"');
    expect(html).toContain("Cinema");
    expect(html).toContain("Mercado");
    expect(html).toContain("hoje em Essenciais");
    expect(html).not.toContain("Salário");
    expect(html).not.toContain("Aportes");
    expect(html).toContain("Apagar grupo");
  });

  it("o formulário de grupo novo não tem apagar", () => {
    const html = render({ editing: "new" });
    expect(html).toContain('aria-label="Novo grupo"');
    expect(html).not.toContain("Apagar grupo");
  });
});

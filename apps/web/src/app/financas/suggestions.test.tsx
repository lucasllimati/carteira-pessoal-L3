import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import * as api from "@/lib/api";
import type { FinanceAccount, RecurringSuggestion } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";

import { RecurringSuggestions, RuleSuggestions, recurringSuggestionActions } from "./suggestions";

vi.mock("@/lib/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("@/lib/api")>()),
  createRecurring: vi.fn(async () => ({})),
  createForecast: vi.fn(async () => ({})),
}));

const accounts = [{ id: "a1", name: "Conta Inter", archived: false } as FinanceAccount];
const categories: FinanceCategory[] = [
  { id: "c1", name: "Lazer", kind: "expense", fallback: false, neutral: false },
  { id: "c2", name: "Salário", kind: "income", fallback: false, neutral: false },
];

const item = (extra: Partial<RecurringSuggestion> = {}): RecurringSuggestion => ({
  pattern: "NETFLIX.COM",
  category_id: "c1",
  amount: "55.90",
  every_months: 1,
  last: "2026-12",
  next: "2027-01",
  count: 4,
  day: 12,
  account_id: "a1",
  ...extra,
});

function render(items: RecurringSuggestion[], extra: { hidden?: boolean } = {}) {
  return renderToStaticMarkup(
    <RecurringSuggestions
      items={items}
      categories={categories}
      accounts={accounts}
      hidden={extra.hidden ?? false}
      onAccepted={async () => {}}
    />,
  );
}

describe("RecurringSuggestions", () => {
  it("oferece criar o recorrente primeiro e a previsão em seguida", () => {
    const html = render([item()]);

    const recurring = html.indexOf("Criar recorrente: Netflix.com");
    const forecast = html.indexOf("Adicionar previsão: Netflix.com");
    expect(recurring).toBeGreaterThan(-1);
    expect(forecast).toBeGreaterThan(recurring);
  });

  it("diz em que conta, que dia e a partir de quando o recorrente seria lançado", () => {
    const html = render([item()]);

    expect(html).toContain(
      "Recorrente na conta Conta Inter: todo mês, no dia 12, a partir de jan/27.",
    );
  });

  it("liga a dica ao botão de criar o recorrente (leitor de tela)", () => {
    const html = render([item()]);

    const hint = /<p id="([^"]+)"[^>]*>Recorrente na conta/.exec(html);
    expect(hint).not.toBeNull();
    expect(html).toContain(`aria-describedby="${hint?.[1]}"`);
    // A previsão não tem dica própria: o botão não aponta para nada.
    const forecast = /<button[^>]*aria-label="Adicionar previsão: Netflix.com"[^>]*>/.exec(html);
    expect(forecast?.[0]).not.toContain("aria-describedby");
  });

  it("explica por que não há recorrente quando a conta está arquivada", () => {
    const html = render([item({ account_id: null })]);

    expect(html).toContain("a conta da última cobrança precisa estar ativa");
  });

  it("uma conta arquivada na lista (sugestão velha) também não oferece o recorrente", () => {
    const archived = [{ id: "a1", name: "Conta Inter", archived: true } as FinanceAccount];
    const html = renderToStaticMarkup(
      <RecurringSuggestions
        items={[item()]}
        categories={categories}
        accounts={archived}
        hidden={false}
        onAccepted={async () => {}}
      />,
    );

    expect(html).not.toContain("Criar recorrente");
  });

  it("sem conta (arquivada) só oferece a previsão", () => {
    const html = render([item({ account_id: null })]);

    expect(html).not.toContain("Criar recorrente");
    expect(html).toContain("Adicionar previsão: Netflix.com");
  });

  it("com a conta fora da lista também só oferece a previsão", () => {
    const html = render([item({ account_id: "sumiu" })]);

    expect(html).not.toContain("Criar recorrente");
  });

  it("com os valores ocultos esconde o valor e os botões", () => {
    const html = render([item()], { hidden: true });

    expect(html).not.toContain("55,90");
    expect(html).not.toContain("Criar recorrente");
    expect(html).not.toContain("Adicionar previsão:");
    expect(html).not.toContain("Recorrente na conta");
  });

  it("não marca uma categoria de receita que o histórico trouxe (estorno): pede a escolha", () => {
    const html = render([item({ category_id: "c2" })]);

    expect(html).toContain('<option value="" selected="">Escolha a categoria</option>');
    expect(html).not.toContain('selected="">Salário');
  });

  it("marca a categoria do histórico quando ela é de gasto", () => {
    expect(render([item()])).toContain('<option value="c1" selected="">Lazer</option>');
  });

  it("não aparece sem sugestão nem sem categoria de gasto", () => {
    expect(render([])).toBe("");
    expect(
      renderToStaticMarkup(
        <RecurringSuggestions
          items={[item()]}
          categories={[categories[1]]}
          accounts={accounts}
          hidden={false}
          onAccepted={async () => {}}
        />,
      ),
    ).toBe("");
  });
});

describe("recurringSuggestionActions", () => {
  beforeEach(() => {
    vi.mocked(api.createRecurring).mockClear();
    vi.mocked(api.createForecast).mockClear();
  });

  it("criar recorrente envia a saída com o dia, a conta e a categoria escolhida", async () => {
    const accepted: string[] = [];
    const [recurring] = recurringSuggestionActions(item(), "Conta Inter", async (m) => {
      accepted.push(m);
    });

    await recurring.run("c1");

    expect(api.createRecurring).toHaveBeenCalledWith({
      description: "Netflix.com",
      account_id: "a1",
      category_id: "c1",
      amount: "-55.90",
      day: 12,
      every_months: 1,
      start: "2027-01",
      end: null,
    });
    expect(accepted).toEqual([
      'Recorrente criado: começa em janeiro de 2027. Você confirma cada mês em Lançamentos, em "Recorrentes do mês".',
    ]);
    expect(api.createForecast).not.toHaveBeenCalled();
  });

  it("adicionar previsão envia o valor e o intervalo, sem recorrente", async () => {
    const accepted: string[] = [];
    const actions = recurringSuggestionActions(
      item({ every_months: 2 }),
      "Conta Inter",
      async (m) => {
        accepted.push(m);
      },
    );

    await actions[1].run("c1");

    expect(api.createForecast).toHaveBeenCalledWith({
      name: "Netflix.com",
      category_id: "c1",
      amount: "55.90",
      start: "2027-01",
      every_months: 2,
      end: null,
    });
    expect(accepted).toEqual(["Previsão adicionada."]);
    expect(api.createRecurring).not.toHaveBeenCalled();
  });

  it("sem conta ativa só há a previsão", () => {
    const actions = recurringSuggestionActions(item(), undefined, async () => {});

    expect(actions.map((a) => a.label)).toEqual(["Adicionar previsão"]);
  });

  it("um erro do servidor sobe para a linha mostrar (nada é avisado como criado)", async () => {
    vi.mocked(api.createRecurring).mockRejectedValueOnce(new Error("Nome inválido."));
    const accepted: string[] = [];
    const [recurring] = recurringSuggestionActions(item(), "Conta Inter", async (m) => {
      accepted.push(m);
    });

    await expect(recurring.run("c1")).rejects.toThrow("Nome inválido.");
    expect(accepted).toEqual([]);
  });
});

describe("RuleSuggestions", () => {
  it("segue com um botão principal e sem dica", () => {
    const html = renderToStaticMarkup(
      <RuleSuggestions
        items={[{ pattern: "UBER TRIP", category_id: null, count: 3 }]}
        categories={categories}
        hidden={false}
        onAccepted={async () => {}}
      />,
    );

    expect(html).toContain("Criar regra: UBER TRIP");
    expect(html).not.toContain("aria-describedby");
    expect(html).not.toContain("Criar recorrente");
  });
});

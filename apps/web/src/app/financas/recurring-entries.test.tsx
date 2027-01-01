import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { FinanceAccount, RecurringOccurrence } from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";

import {
  CustomAmountForm,
  OccurrenceList,
  OccurrenceRow,
  RecurringFormView,
} from "./recurring-entries";

const account = {
  id: "a1",
  name: "Conta corrente",
  currency: "BRL",
  archived: false,
} as FinanceAccount;
const accounts = new Map([[account.id, account]]);
const categories: FinanceCategory[] = [
  { id: "c1", name: "Moradia", kind: "expense", fallback: false, neutral: false },
  { id: "c2", name: "Salário", kind: "income", fallback: false, neutral: false },
];

const occurrence = (extra: Partial<RecurringOccurrence> = {}): RecurringOccurrence => ({
  recurring_id: "r1",
  description: "Aluguel",
  account_id: "a1",
  category_id: "c1",
  amount: "-1500.00",
  date: "2026-12-05",
  state: "open",
  transaction_id: null,
  suggested_amount: null,
  suggested_count: 0,
  missing: false,
  ...extra,
});

const noop = async () => {};

function row(item: RecurringOccurrence, extra: { hidden?: boolean; today?: string } = {}) {
  return renderToStaticMarkup(
    <ul>
      <OccurrenceRow
        item={item}
        account={account}
        hidden={extra.hidden ?? false}
        today={extra.today ?? "2026-12-22"}
        busy={false}
        onPost={noop}
        onSkip={noop}
        onReopen={noop}
      />
    </ul>,
  );
}

function list(items: RecurringOccurrence[], hidden = false) {
  return renderToStaticMarkup(
    <OccurrenceList
      items={items}
      accounts={accounts}
      hidden={hidden}
      today="2026-12-22"
      busy={null}
      onPost={noop}
      onSkip={noop}
      onReopen={noop}
      onManage={vi.fn()}
    />,
  );
}

describe("OccurrenceRow", () => {
  it("em aberto e já no dia: oferece lançar, outro valor e pular", () => {
    const html = row(occurrence());
    expect(html).toContain("Aluguel");
    expect(html).toContain("A lançar");
    expect(html).toContain("05/12");
    expect(html).toContain('aria-label="Lançar: Aluguel"');
    expect(html).toContain('aria-label="Outro valor: Aluguel"');
    expect(html).toContain('aria-label="Pular neste mês: Aluguel"');
  });

  it("mostra a saída com sinal e o texto para leitor de tela", () => {
    const html = row(occurrence());
    expect(html).toMatch(/R\$\s1\.500,00/);
    expect(html).toContain("(saída)");
  });

  it("mostra a entrada como entrada", () => {
    const html = row(occurrence({ description: "Salário", amount: "5000.00" }));
    expect(html).toContain("(entrada)");
    expect(html).toContain("text-gain");
  });

  it("antes do dia previsto não deixa lançar, só pular", () => {
    const html = row(occurrence({ date: "2026-12-28" }));
    expect(html).toContain("Previsto");
    expect(html).not.toContain('aria-label="Lançar: Aluguel"');
    expect(html).not.toContain("Outro valor");
    expect(html).toContain("Pular neste mês");
  });

  it("já lançado: sem ações e com o selo", () => {
    const html = row(occurrence({ state: "posted", transaction_id: "t1" }));
    expect(html).toContain("Lançado");
    expect(html).not.toContain("Pular");
    expect(html).not.toContain("Outro valor");
  });

  it("pulado: só oferece desfazer", () => {
    const html = row(occurrence({ state: "skipped" }));
    expect(html).toContain("Pulado");
    expect(html).toContain('aria-label="Desfazer o pulo: Aluguel"');
    expect(html).not.toContain("Outro valor");
  });

  it("já está nos lançamentos: oferece lançar mesmo assim ou pular", () => {
    const html = row(occurrence({ state: "arrived", transaction_id: "t9" }));
    expect(html).toContain("Já está nos lançamentos");
    expect(html).toContain("Lançar mesmo assim");
    expect(html).toContain("Pular neste mês");
  });

  it("com os valores ocultos não mostra o valor", () => {
    const html = row(occurrence(), { hidden: true });
    expect(html).not.toContain("1.500");
    expect(html).not.toMatch(/-\s*R\$/);
  });
});

describe("OccurrenceList", () => {
  it("sem nada neste mês, convida a cadastrar", () => {
    const html = list([]);
    expect(html).toContain("Nada recorrente previsto para este mês.");
    expect(html).toContain("Ver ou cadastrar recorrentes");
  });

  it("conta o que falta resolver, no singular e no plural", () => {
    const one = list([occurrence(), occurrence({ recurring_id: "r2", state: "posted" })]);
    expect(one).toContain("1 recorrente por resolver");
    const two = list([occurrence(), occurrence({ recurring_id: "r2", state: "arrived" })]);
    expect(two).toContain("2 recorrentes por resolver");
  });

  it("tudo lançado ou pulado: avisa que está resolvido", () => {
    const html = list([
      occurrence({ state: "posted" }),
      occurrence({ recurring_id: "r2", state: "skipped" }),
    ]);
    expect(html).toContain("Tudo resolvido neste mês.");
  });
});

describe("RecurringFormView", () => {
  const render = (saved: Parameters<typeof RecurringFormView>[0]["saved"]) =>
    renderToStaticMarkup(
      <RecurringFormView
        saved={saved}
        month="2026-12"
        accounts={[account]}
        allAccounts={[account]}
        categories={categories}
        onSaved={noop}
        onCancel={vi.fn()}
      />,
    );

  it("novo: campos em branco, dia 5, todo mês, começando no mês aberto", () => {
    const html = render(null);
    expect(html).toContain("Cadastrar recorrente");
    expect(html).toContain('value="5"');
    expect(html).toContain('value="2026-12"');
    expect(html).toContain("Saída (gasto)");
    expect(html).toContain("Entrada (receita)");
    expect(html).toContain("Em mês mais curto vale o último dia.");
  });

  it("edição: traz os valores do modelo, sem sinal e com vírgula", () => {
    const html = render({
      id: "r1",
      description: "Internet",
      account_id: "a1",
      category_id: "c1",
      amount: "-129.90",
      day: 12,
      every_months: 1,
      start: "2026-01",
      end: "2027-06",
    });
    expect(html).toContain("Salvar alterações");
    expect(html).toContain('value="Internet"');
    expect(html).toContain('value="129,90"');
    expect(html).toContain('value="2027-06"');
  });
});

describe("CustomAmountForm: valor sugerido", () => {
  const luz = occurrence({
    description: "Luz",
    amount: "-300.00",
    suggested_amount: "-356.67",
    suggested_count: 3,
    missing: false,
  });

  function form(item: RecurringOccurrence, value: string, hidden = false) {
    return renderToStaticMarkup(
      <CustomAmountForm
        item={item}
        currency="BRL"
        hidden={hidden}
        busy={false}
        value={value}
        onChange={vi.fn()}
        onSubmit={vi.fn()}
        onCancel={vi.fn()}
      />,
    );
  }

  it("mostra de onde vem o valor, sem o sinal, e o campo traz o que foi passado", () => {
    const html = form(luz, "356,67");

    expect(html).toMatch(/Média dos últimos 3 lançamentos:\s*R\$\s356,67/);
    // O sentido é o do modelo: a dica nunca leva o sinal (o `Intl` põe "-R$ 356,67").
    expect(html).not.toMatch(/[-−]\s*R\$/);
    expect(html).toContain('value="356,67"');
  });

  it("liga a dica ao campo para o leitor de tela", () => {
    const html = form(luz, "356,67");
    const hint = /<p id="([^"]+)"[^>]*>Média dos/.exec(html);

    expect(hint).not.toBeNull();
    expect(html).toContain(`aria-describedby="${hint![1]}"`);
    expect(form(occurrence(), "")).not.toContain("aria-describedby");
  });

  it("com um só lançamento diz que é o último", () => {
    const html = form({ ...luz, suggested_amount: "-310.00", suggested_count: 1 }, "310,00");

    expect(html).toContain("Valor do último lançamento");
    expect(html).not.toContain("Média dos");
  });

  it("sem sugestão não tem dica", () => {
    const html = form(occurrence(), "");

    expect(html).not.toContain("Média dos");
    expect(html).not.toContain("Valor do último");
    expect(html).toContain('placeholder="342,50"');
  });

  it("com os valores ocultos a dica não revela o número", () => {
    const html = form(luz, "", true);

    expect(html).toContain("Média dos últimos 3 lançamentos");
    expect(html).not.toContain("356");
    expect(html).toContain('value=""');
  });

  it("entrada também mostra a média sem sinal", () => {
    const salary = occurrence({
      description: "Salário",
      amount: "5000.00",
      suggested_amount: "5250.00",
      suggested_count: 2,
      missing: false,
    });

    expect(form(salary, "5250,00")).toMatch(/Média dos últimos 2 lançamentos:\s*R\$\s5\.250,00/);
  });
});

import { describe, expect, it } from "vitest";

import type { FinanceSummary, Holding, NetWorthPoint, TaxMonth } from "./api";
import type { FinanceCategory } from "./finance";
import { financeStory, fixedIncomeStory, netWorthStory, taxStory } from "./screen-stories";

const clean = (text: string | null) => text?.replaceAll("\u00a0", " ") ?? null;

describe("financeStory", () => {
  const categories = [{ id: "m", name: "Mercado" }] as FinanceCategory[];
  const flow = (month: string, expense: string) => ({
    month,
    currency: "BRL" as const,
    income: "0.00",
    expense,
  });
  const summary = (expense: string, closed: string[] = []) =>
    ({
      month: "2026-12",
      accounts: [{ kind: "checking", currency: "BRL", balance: "1.00", archived: false }],
      totals: [{ category_id: "m", currency: "BRL", kind: "expense", total: "60.00", count: 2 }],
      trend: [flow("2026-12", expense)],
      closed: closed.map((value, i) => flow(`2026-0${i + 1}`, value)),
    }) as unknown as FinanceSummary;
  const story = (s: FinanceSummary, now = "2026-12", hidden = false) =>
    clean(financeStory(s, categories, now, hidden));

  it("no mês em curso não diz que está abaixo da média", () => {
    expect(story(summary("100.00", ["150.00", "250.00"]))).toBe(
      "Este mês você gastou R$ 100,00 até agora; a média dos meses fechados é R$ 200,00. O que mais pesou foi Mercado: R$ 60,00.",
    );
    expect(story(summary("300.00", ["200.00"]))).toContain(
      "até agora, já acima da média dos meses anteriores (R$ 200,00)",
    );
  });

  it("no mês fechado compara com a média", () => {
    expect(story(summary("100.00", ["200.00"]), "2027-01")).toBe(
      "Em dezembro de 2026 você gastou R$ 100,00, abaixo da média dos meses anteriores (R$ 200,00). O que mais pesou foi Mercado: R$ 60,00.",
    );
  });

  it("some sem gasto, sem conta e com valores ocultos", () => {
    expect(story(summary("0.00", ["200.00"]))).toBeNull();
    expect(story({ ...summary("100.00"), accounts: [] })).toBeNull();
    expect(story(summary("100.00"), "2026-12", true)).toBeNull();
  });
});

describe("netWorthStory", () => {
  const point = (month: string, invested: string, accounts: string, total: string) =>
    ({ month, invested, accounts, holdings: "0.00", cards: "0.00", total }) as NetWorthPoint;
  const points = [
    point("2026-10", "100.00", "50.00", "150.00"),
    point("2026-11", "100.00", "80.00", "180.00"),
    point("2026-12", "300.00", "60.00", "360.00"),
  ];

  it("diz quanto mudou no mês e o que mais mudou", () => {
    expect(clean(netWorthStory(points, false))).toBe(
      "Pelo custo, seu patrimônio em reais cresceu R$ 180,00 este mês; a maior mudança foi em ações e fundos (+R$ 200,00).",
    );
  });

  it("queda, mês parado e fonte que entrou agora", () => {
    const fall = [points[2], point("2027-01", "300.00", "10.00", "310.00")];
    expect(clean(netWorthStory(fall, false))).toBe(
      "Pelo custo, seu patrimônio em reais diminuiu R$ 50,00 este mês; a maior mudança foi em contas (−R$ 50,00).",
    );
    expect(netWorthStory([points[0], { ...points[0], month: "2026-11" }], false)).toBe(
      "Pelo custo, seu patrimônio em reais não mudou este mês.",
    );
    const late = [
      point("2026-11", "100.00", "0.00", "100.00"),
      point("2026-12", "100.00", "900.00", "1000.00"),
    ];
    expect(netWorthStory(late, false)).toContain(", que entrou no histórico agora.");
  });

  it("some com um mês só e com valores ocultos", () => {
    expect(netWorthStory(points.slice(0, 1), false)).toBeNull();
    expect(netWorthStory(points, true)).toBeNull();
  });
});

describe("fixedIncomeStory", () => {
  const holding = (over: Partial<Holding>) =>
    ({
      name: "CDB Exemplo",
      currency: "BRL",
      current_value: "1000.00",
      yield_amount: "50.00",
      is_emergency_reserve: false,
      closed: false,
      incomplete: false,
      maturity_date: null,
      ...over,
    }) as Holding;
  const story = (list: Holding[], hidden = false) =>
    clean(fixedIncomeStory(list, "2026-12-16", hidden));

  it("soma a moeda principal, com a reserva, e aponta o próximo vencimento", () => {
    const list = [
      holding({ maturity_date: "2028-01-10" }),
      holding({ name: "Tesouro", maturity_date: "2027-02-10", is_emergency_reserve: true }),
      holding({ name: "Vencido", maturity_date: "2026-12-15" }),
      holding({ currency: "USD" }),
      holding({ closed: true }),
    ];
    expect(story(list)).toBe(
      "Você tem R$ 3.000,00 em 3 investimentos, contando a reserva, com R$ 150,00 de rendimento até o último saldo. O próximo a vencer é Tesouro, em 10/02/2027.",
    );
    expect(story(list, true)).toBe(
      "Você tem 3 investimentos aqui, contando a reserva. O próximo a vencer é Tesouro, em 10/02/2027.",
    );
  });

  it("perda, rendimento desconhecido e só encerrados", () => {
    expect(story([holding({ yield_amount: "-20.00" })])).toBe(
      "Você tem R$ 1.000,00 em 1 investimento, R$ 20,00 abaixo do que foi aplicado.",
    );
    expect(story([holding({ incomplete: true })])).toBe("Você tem R$ 1.000,00 em 1 investimento.");
    expect(story([holding({ closed: true })])).toBeNull();
  });
});

describe("taxStory", () => {
  const month = (over: Partial<TaxMonth>) =>
    ({
      month: "2026-11",
      darf: "210.00",
      due_date: "2026-12-31",
      estimated: false,
      uncertain: false,
      payment: null,
      status: "pending",
      ...over,
    }) as TaxMonth;
  const story = (list: TaxMonth[], hidden = false) => clean(taxStory(list, "2026-12-16", hidden));
  const late = month({
    month: "2026-05",
    due_date: "2026-06-30",
    status: "overdue",
    darf: "40.00",
  });

  it("vencido vem antes do que está a pagar", () => {
    expect(story([late, month({ estimated: true })])).toBe(
      "O DARF de maio de 2026 venceu sem pagamento informado, R$ 40,00 sem multa e juros; há um DARF de R$ 210,00 (estimado) a pagar até 31/12/2026.",
    );
    expect(story([late, late])).toBe(
      "2 DARFs venceram sem pagamento informado, R$ 80,00 sem multa e juros.",
    );
  });

  it("o valor que pode mudar vem marcado", () => {
    expect(story([month({ uncertain: true })])).toBe(
      "Há um DARF de R$ 210,00 (a conferir) a pagar até 31/12/2026.",
    );
    expect(story([month({ uncertain: true, estimated: true })])).toContain(
      "R$ 210,00 (estimado, a conferir)",
    );
  });

  it("nada a pagar, sem vendas e valores ocultos", () => {
    expect(story([month({ darf: "0.00", due_date: null })])).toBe(
      "Nenhum DARF a pagar pelos seus lançamentos.",
    );
    expect(story([])).toBeNull();
    expect(story([late, month({})], true)).not.toContain("R$");
  });
});

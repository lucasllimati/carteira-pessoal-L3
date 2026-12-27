import { describe, expect, it } from "vitest";

import type { FinanceAccount, ForecastOccurrence, RecurringOccurrence } from "./api";
import { dailyAllowance, type AllowanceInput } from "./daily-allowance";
import type { FinanceCategory, FinanceMonthFlow } from "./finance";

const account = (over: Partial<FinanceAccount>): FinanceAccount =>
  ({
    id: "bank",
    kind: "checking",
    currency: "BRL",
    balance: "5000.00",
    archived: false,
    ...over,
  }) as FinanceAccount;

const CARD = account({ id: "card", kind: "credit_card", balance: "-900.00" });

const flow = (month: string, income: string, expense: string): FinanceMonthFlow => ({
  month,
  currency: "BRL",
  income,
  expense,
});

const due = (over: Partial<RecurringOccurrence>): RecurringOccurrence => ({
  recurring_id: "r1",
  description: "Aluguel",
  account_id: "bank",
  category_id: "home",
  amount: "-400.00",
  date: "2026-12-28",
  state: "open",
  transaction_id: null,
  suggested_amount: null,
  suggested_count: 0,
  missing: false,
  ...over,
});

const SALARY = due({
  recurring_id: "r2",
  description: "Salário",
  category_id: "pay",
  amount: "5000.00",
  state: "posted",
});

const planned = (over: Partial<ForecastOccurrence>): ForecastOccurrence => ({
  forecast_id: "f1",
  name: "IPVA",
  category_id: "car",
  amount: "300.00",
  realized: null,
  covered_by: null,
  ...over,
});

const category = (id: string, over: Partial<FinanceCategory> = {}): FinanceCategory => ({
  id,
  kind: "expense",
  name: id,
  fallback: false,
  neutral: false,
  ...over,
});

const CATEGORIES = [
  category("home"),
  category("car"),
  category("pay", { kind: "income" }),
  category("invest", { neutral: true }),
  category("owed", { name: "Para terceiros (a receber)" }),
];

const month = (installments = "0.00") => ({
  month: "2026-12",
  forecast: "0.00",
  installments,
  recurring: "0.00",
  budget: "0.00",
  budgeted: "0.00",
  categories: [],
});

/** 25/12: entraram 5.000 (o salário já lançado) e saíram 3.000. */
const input = (over: Partial<AllowanceInput> = {}): AllowanceInput => ({
  summary: {
    month: "2026-12",
    accounts: [account({})],
    trend: [flow("2026-12", "5000.00", "3000.00")],
    closed: [],
  },
  categories: CATEGORIES,
  due: [SALARY],
  projection: { months: [month()], occurrences: [] },
  contribution: null,
  invoices: [],
  today: "2026-12-25",
  ...over,
});

describe("quanto dá para gastar por dia", () => {
  it("tira do que sobrou as contas fixas que faltam e o aporte, e divide pelos dias com hoje", () => {
    const result = dailyAllowance(
      input({ due: [SALARY, due({})], contribution: { planned: "500.00", done: "0.00" } }),
    );

    expect(result).toMatchObject({
      days: 7,
      end: "2026-12-31",
      net: "2000.00",
      income: { source: "recurring", amount: "0.00" },
      fixed: "400.00",
      contribution: "500.00",
      free: "1100.00",
      perDay: "157.14",
    });
  });

  it("soma o salário que ainda não entrou e ignora o que já foi lançado, pulado ou chegou", () => {
    const result = dailyAllowance(
      input({
        due: [
          { ...SALARY, state: "open" },
          due({ state: "posted" }),
          due({ recurring_id: "r3", state: "skipped" }),
          due({ recurring_id: "r4", state: "arrived" }),
        ],
      }),
    );

    expect(result).toMatchObject({
      income: { source: "recurring", amount: "5000.00" },
      fixed: "0.00",
      hasFixed: true,
      free: "7000.00",
    });
  });

  it("sem receita nos recorrentes, usa a média dos meses fechados menos o que já entrou", () => {
    const closed = [
      flow("2026-09", "0.00", "0.00"), // sem movimento: fora da média
      flow("2026-10", "6000.00", "100.00"),
      flow("2026-11", "7000.00", "100.00"),
    ];
    const base = input();

    expect(
      dailyAllowance({ ...base, due: [], summary: { ...base.summary, closed } }),
    ).toMatchObject({
      income: { source: "average", amount: "1500.00", months: 2 },
      hasFixed: false,
      free: "3500.00",
    });
    const more = [flow("2026-12", "9000.00", "3000.00")];
    expect(
      dailyAllowance({ ...base, due: [], summary: { ...base.summary, trend: more, closed } }),
    ).toMatchObject({ income: { source: "average", amount: "0.00" }, free: "6000.00" });
  });

  it("no aporte vale o maior entre o combinado e o já feito; resgate não vira dinheiro para gastar", () => {
    const amount = (planned_: string | null, done: string) =>
      dailyAllowance(input({ contribution: { planned: planned_, done } }))?.contribution;

    expect(amount("500.00", "200.00")).toBe("500.00");
    expect(amount("500.00", "800.00")).toBe("800.00");
    expect(amount(null, "300.00")).toBe("300.00");
    expect(amount(null, "-300.00")).toBe("0.00");
  });

  it("deixa de fora o que o resumo também não soma: aporte, terceiros e outra moeda", () => {
    const usd = account({ id: "usd", currency: "USD" });
    const base = input();
    const result = dailyAllowance({
      ...base,
      summary: { ...base.summary, accounts: [account({}), usd] },
      due: [
        SALARY,
        due({ recurring_id: "a", category_id: "invest" }),
        due({ recurring_id: "b", category_id: "owed" }),
        due({ recurring_id: "c", account_id: "usd" }),
        due({ recurring_id: "d", category_id: null, amount: "-10.00" }),
      ],
    });

    expect(result?.fixed).toBe("10.00");
  });

  it("conta as previsões em aberto e as parcelas que faltam chegar, sem repetir as cobertas", () => {
    const result = dailyAllowance(
      input({
        projection: {
          months: [month("120.00")],
          occurrences: [
            planned({}),
            planned({ forecast_id: "f2", realized: "290.00" }),
            planned({ forecast_id: "f3", covered_by: "Seguro" }),
          ],
        },
      }),
    );

    expect(result).toMatchObject({ fixed: "420.00", hasFixed: true, free: "1580.00" });
  });

  it("quando não sobra, diz quanto falta em vez de um valor por dia", () => {
    const result = dailyAllowance(input({ contribution: { planned: "2500.00", done: "0.00" } }));

    expect(result).toMatchObject({ free: "-500.00", perDay: null });
    const zero = dailyAllowance(input({ contribution: { planned: "2000.00", done: "0.00" } }));
    expect(zero).toMatchObject({ free: "0.00", perDay: null });
  });

  it("arredonda para baixo: a soma dos dias nunca passa do que sobra", () => {
    const result = dailyAllowance(input({ contribution: { planned: "1900.00", done: "0.00" } }));

    expect(result).toMatchObject({ free: "100.00", perDay: "14.28" });
  });

  it("sem nenhuma receita conhecida não há conta a fazer", () => {
    const base = input();
    const empty = { ...base.summary, trend: [flow("2026-12", "0.00", "50.00")] };

    expect(dailyAllowance({ ...base, due: [due({})], summary: empty })).toBeNull();
  });

  it("conta os dias em qualquer mês, até o último", () => {
    const at = (today: string) => {
      const base = input();
      const key = today.slice(0, 7);
      const summary = { ...base.summary, month: key, trend: [flow(key, "100.00", "0.00")] };
      const result = dailyAllowance({ ...base, summary, today });
      return [result?.days, result?.end];
    };

    expect(at("2026-12-31")).toEqual([1, "2026-12-31"]);
    expect(at("2027-02-01")).toEqual([28, "2027-02-28"]);
    expect(at("2028-02-10")).toEqual([20, "2028-02-29"]);
  });
});

describe("o dinheiro em conta cobre o que vence no mês?", () => {
  const withCash = (cash: string, over: Partial<AllowanceInput> = {}) => {
    const base = input();
    return dailyAllowance({
      ...base,
      summary: { ...base.summary, accounts: [account({ balance: cash }), CARD] },
      due: [SALARY, due({})],
      invoices: [{ total: "900.00", paid: "100.00" }],
      ...over,
    })?.shortage;
  };

  it("avisa quando as faturas e as contas fixas passam do que há nas contas", () => {
    expect(withCash("1000.00")).toEqual({ cash: "1000.00", bills: "400.00", invoices: "800.00" });
    expect(withCash("1200.00")).toBeNull();
  });

  it("conta com o salário que ainda vai entrar", () => {
    expect(withCash("0.00", { due: [{ ...SALARY, state: "open" }, due({})] })).toBeNull();
  });

  it("a conta fixa que cai no cartão não sai da conta neste mês, e fatura a mais não vira saldo", () => {
    expect(withCash("800.00", { due: [SALARY, due({ account_id: "card" })] })).toBeNull();
    const credit = [
      { total: "900.00", paid: "0.00" },
      { total: "100.00", paid: "500.00" },
    ];
    expect(withCash("1000.00", { invoices: credit })).toMatchObject({ invoices: "900.00" });
  });
});

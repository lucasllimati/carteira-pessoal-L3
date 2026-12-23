import { describe, expect, it } from "vitest";

import type { Recurring, RecurringSuggestion } from "./api";
import {
  canPost,
  customAmount,
  customFormShown,
  formFromRecurring,
  parseRecurringForm,
  recurrenceText,
  recurringFromSuggestion,
  shortDate,
  startingAmount,
  suggestionHint,
  suggestionLabel,
  unsignedAmount,
  type RecurringForm,
} from "./recurring";

const form = (extra: Partial<RecurringForm> = {}): RecurringForm => ({
  description: "Aluguel",
  kind: "expense",
  amount: "1.500,00",
  accountId: "conta",
  categoryId: "",
  day: "5",
  every: "1",
  start: "2026-10",
  end: "",
  ...extra,
});

describe("parseRecurringForm", () => {
  it("monta o corpo com o sinal da saída e sem categoria", () => {
    expect(parseRecurringForm(form())).toEqual({
      ok: true,
      input: {
        description: "Aluguel",
        account_id: "conta",
        category_id: null,
        amount: "-1500.00",
        day: 5,
        every_months: 1,
        start: "2026-10",
        end: null,
      },
    });
  });

  it("entrada fica positiva e leva a categoria e o fim", () => {
    const result = parseRecurringForm(
      form({ kind: "income", amount: "5000", categoryId: "salario", end: "2027-03", day: "31" }),
    );
    expect(result).toMatchObject({
      ok: true,
      input: { amount: "5000", category_id: "salario", end: "2027-03", day: 31 },
    });
  });

  it("junta os espaços da descrição", () => {
    expect(parseRecurringForm(form({ description: "  Plano   de saúde " }))).toMatchObject({
      ok: true,
      input: { description: "Plano de saúde" },
    });
  });

  it.each([
    ["descrição vazia", { description: "  " }, "descrição"],
    ["descrição longa", { description: "x".repeat(81) }, "até 80"],
    ["valor vazio", { amount: "" }, "valor"],
    ["valor zero", { amount: "0,00" }, "valor"],
    ["valor negativo", { amount: "-10" }, "valor"],
    ["sem conta", { accountId: "" }, "conta"],
    ["dia 0", { day: "0" }, "dia"],
    ["dia 32", { day: "32" }, "dia"],
    ["dia quebrado", { day: "5,5" }, "dia"],
    ["intervalo 0", { every: "0" }, "intervalo"],
    ["intervalo 61", { every: "61" }, "intervalo"],
    ["começo inválido", { start: "2026-13" }, "começo"],
    ["fim antes do começo", { end: "2026-09" }, "último mês"],
  ])("recusa %s", (_name, extra, text) => {
    const result = parseRecurringForm(form(extra as Partial<RecurringForm>));
    expect(result.ok).toBe(false);
    expect(result.ok ? "" : result.message).toContain(text);
  });
});

describe("formFromRecurring", () => {
  const model: Recurring = {
    id: "m1",
    description: "Salário",
    account_id: "conta",
    category_id: "cat",
    amount: "5000.00",
    day: 5,
    every_months: 1,
    start: "2026-01",
    end: null,
  };

  it("novo modelo começa no mês aberto, no dia 5, todo mês", () => {
    expect(formFromRecurring(null, "2026-12")).toMatchObject({
      kind: "expense",
      day: "5",
      every: "1",
      start: "2026-12",
      accountId: "",
    });
  });

  it("devolve o valor sem sinal e com vírgula, e o sentido pelo sinal", () => {
    expect(formFromRecurring(model, "2026-12")).toMatchObject({
      kind: "income",
      amount: "5000,00",
    });
    expect(formFromRecurring({ ...model, amount: "-1500.50" }, "2026-12")).toMatchObject({
      kind: "expense",
      amount: "1500,50",
    });
  });

  it("ida e volta: o que sai do formulário é o que entrou", () => {
    const again = parseRecurringForm(formFromRecurring(model, "2026-12"));
    expect(again).toMatchObject({ ok: true, input: { amount: "5000.00", category_id: "cat" } });
  });
});

describe("recurrenceText", () => {
  it("mensal, a cada N meses e anual, com início e fim", () => {
    const base = { day: 5, start: "2026-10", end: null };
    expect(recurrenceText({ ...base, every_months: 1 })).toBe("todo mês, no dia 5 · desde out/26");
    expect(recurrenceText({ ...base, every_months: 2 })).toBe(
      "a cada 2 meses, no dia 5 · desde out/26",
    );
    expect(recurrenceText({ ...base, every_months: 12, end: "2028-10" })).toBe(
      "todo ano, no dia 5 · desde out/26 · até out/28",
    );
  });
});

describe("pequenos auxiliares", () => {
  it("só lança a partir do dia previsto", () => {
    expect(canPost("2026-12-22", "2026-12-22")).toBe(true);
    expect(canPost("2026-12-23", "2026-12-22")).toBe(false);
    expect(canPost("2026-11-30", "2026-12-22")).toBe(true);
  });

  it("data curta", () => {
    expect(shortDate("2026-12-05")).toBe("05/12");
  });

  it("outro valor mantém o sentido do modelo", () => {
    expect(customAmount("-300.00", "342,50")).toBe("-342.50");
    expect(customAmount("5000.00", "5.100,00")).toBe("5100.00");
    expect(customAmount("-300.00", "0")).toBeNull();
    expect(customAmount("-300.00", "-10")).toBeNull();
    expect(customAmount("-300.00", "abc")).toBeNull();
  });
});

describe("recurringFromSuggestion", () => {
  const item: RecurringSuggestion = {
    pattern: "NETFLIX.COM",
    category_id: "lazer",
    amount: "55.90",
    every_months: 1,
    last: "2026-12",
    next: "2027-01",
    count: 4,
    day: 12,
    account_id: "conta",
  };

  it("monta a saída com o nome legível, o dia, a conta e o próximo mês", () => {
    expect(recurringFromSuggestion(item, "outra")).toEqual({
      description: "Netflix.com",
      account_id: "conta",
      category_id: "outra",
      amount: "-55.90",
      day: 12,
      every_months: 1,
      start: "2027-01",
      end: null,
    });
  });

  it("passa o intervalo da sugestão (a cada 2 meses, todo ano)", () => {
    expect(recurringFromSuggestion({ ...item, every_months: 12 }, "x")?.every_months).toBe(12);
  });

  it("não propõe nada sem conta para lançar", () => {
    expect(recurringFromSuggestion({ ...item, account_id: null }, "x")).toBeNull();
  });
});

describe("suggestionHint", () => {
  it("diz a conta, a repetição, o dia e o começo (futuro, então não é desde)", () => {
    const hint = suggestionHint({ day: 12, every_months: 1, next: "2027-01" }, "Conta Inter");

    expect(hint).toBe("Recorrente na conta Conta Inter: todo mês, no dia 12, a partir de jan/27.");
  });

  it("fala de todo ano e de a cada N meses", () => {
    expect(suggestionHint({ day: 3, every_months: 12, next: "2027-03" }, "A")).toContain(
      "todo ano, no dia 3",
    );
    expect(suggestionHint({ day: 3, every_months: 2, next: "2027-03" }, "A")).toContain(
      "a cada 2 meses, no dia 3",
    );
  });
});

describe("valor sugerido para outro valor", () => {
  it("começa o campo com a média, sem sinal e como se digita", () => {
    expect(startingAmount({ suggested_amount: "-356.67" }, false)).toBe("356,67");
    expect(startingAmount({ suggested_amount: "5250.00" }, false)).toBe("5250,00");
    expect(startingAmount({ suggested_amount: "-1234.50" }, false)).toBe("1234,50");
  });

  it("o que vem preenchido é aceito como valor digitado, no sentido do modelo", () => {
    const filled = startingAmount({ suggested_amount: "-356.67" }, false);

    expect(customAmount("-300.00", filled)).toBe("-356.67");
    expect(customAmount("5000.00", startingAmount({ suggested_amount: "5250.00" }, false))).toBe(
      "5250.00",
    );
  });

  it("sem sugestão, ou com os valores ocultos, o campo começa vazio", () => {
    expect(startingAmount({ suggested_amount: null }, false)).toBe("");
    // Preencher mostraria o número no campo, que é justamente o que "ocultar valores" esconde.
    expect(startingAmount({ suggested_amount: "-356.67" }, true)).toBe("");
  });

  it("diz de onde vem o valor: a média ou o último lançamento", () => {
    expect(suggestionLabel(3)).toBe("Média dos últimos 3 lançamentos");
    expect(suggestionLabel(2)).toBe("Média dos últimos 2 lançamentos");
    expect(suggestionLabel(1)).toBe("Valor do último lançamento");
  });

  it("tira só o sinal da frente", () => {
    expect(unsignedAmount("-356.67")).toBe("356.67");
    expect(unsignedAmount("5250.00")).toBe("5250.00");
  });

  it("se os valores forem ocultados com o campo aberto e preenchido, o formulário se recolhe", () => {
    // Fechado: nunca à vista.
    expect(customFormShown(false, false, false)).toBe(false);
    expect(customFormShown(false, true, true)).toBe(false);
    // Aberto com os valores visíveis: à vista até ocultar.
    expect(customFormShown(true, false, false)).toBe(true);
    expect(customFormShown(true, true, false)).toBe(false);
    // Aberto já oculto (campo vazio): fica, oculto ou não.
    expect(customFormShown(true, true, true)).toBe(true);
    expect(customFormShown(true, false, true)).toBe(true);
  });
});

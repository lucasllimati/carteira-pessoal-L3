import type { OccurrenceState, Recurring, RecurringInput, RecurringSuggestion } from "./api";
import { suggestionName } from "./finance";
import { formatMonth } from "./format";
import { DECIMAL_HINT, parseDecimalInput } from "./forms";
import { count } from "./plural";

/** Mesmos tetos do servidor (`MAX_DESCRIPTION` e `MAX_RECURRING` dos lançamentos recorrentes). */
export const MAX_DESCRIPTION = 80;
export const MAX_RECURRING = 200;

const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/;

export type RecurringForm = {
  description: string;
  kind: "expense" | "income";
  /** O valor sem sinal, como a pessoa digita ("1.500,00"). */
  amount: string;
  accountId: string;
  /** Vazio = sem categoria (as regras decidem, como no lançamento à mão). */
  categoryId: string;
  day: string;
  every: string;
  start: string;
  end: string;
};

export type RecurringFormResult =
  { ok: true; input: RecurringInput } | { ok: false; message: string };

function whole(text: string, min: number, max: number): number | null {
  const value = text.trim() === "" ? Number.NaN : Number(text);
  return Number.isInteger(value) && value >= min && value <= max ? value : null;
}

/**
 * Confere o formulário antes de enviar e monta o corpo: o sinal sai do "Saída/Entrada",
 * o dia vai de 1 a 31, o intervalo de 1 a 60 meses e o fim não vem antes do começo. A
 * conta fica no servidor; aqui só se evita a ida e volta por um erro que dá para ver.
 */
export function parseRecurringForm(form: RecurringForm): RecurringFormResult {
  const description = form.description.trim().replace(/\s+/g, " ");
  if (description === "") return { ok: false, message: "Dê uma descrição (ex.: Aluguel)." };
  if (description.length > MAX_DESCRIPTION) {
    return { ok: false, message: `A descrição pode ter até ${MAX_DESCRIPTION} caracteres.` };
  }
  const value = parseDecimalInput(form.amount, 2);
  if (value === null || value.startsWith("-") || /^0(\.0+)?$/.test(value)) {
    return { ok: false, message: `Informe o valor (${DECIMAL_HINT}).` };
  }
  if (form.accountId === "") return { ok: false, message: "Escolha a conta." };
  const day = whole(form.day, 1, 31);
  if (day === null) return { ok: false, message: "O dia vai de 1 a 31." };
  const every = whole(form.every, 1, 60);
  if (every === null) return { ok: false, message: "O intervalo vai de 1 a 60 meses." };
  if (!MONTH_RE.test(form.start)) return { ok: false, message: "Informe o mês de começo." };
  if (form.end !== "" && (!MONTH_RE.test(form.end) || form.end < form.start)) {
    return { ok: false, message: "O último mês não pode vir antes do primeiro." };
  }
  return {
    ok: true,
    input: {
      description,
      account_id: form.accountId,
      category_id: form.categoryId === "" ? null : form.categoryId,
      amount: form.kind === "expense" ? `-${value}` : value,
      day,
      every_months: every,
      start: form.start,
      end: form.end === "" ? null : form.end,
    },
  };
}

/** O formulário de um modelo que já existe (o valor volta sem sinal e com vírgula). */
export function formFromRecurring(model: Recurring | null, month: string): RecurringForm {
  if (model === null) {
    return {
      description: "",
      kind: "expense",
      amount: "",
      accountId: "",
      categoryId: "",
      day: "5",
      every: "1",
      start: month,
      end: "",
    };
  }
  const out = model.amount.startsWith("-");
  return {
    description: model.description,
    kind: out ? "expense" : "income",
    amount: (out ? model.amount.slice(1) : model.amount).replace(".", ","),
    accountId: model.account_id,
    categoryId: model.category_id ?? "",
    day: String(model.day),
    every: String(model.every_months),
    start: model.start,
    end: model.end ?? "",
  };
}

/**
 * O recorrente que um gasto que volta (sugestão do histórico) propõe: o nome legível, a
 * saída com o valor mais recente, o dia que costuma cair e a conta da última cobrança,
 * a partir do próximo mês esperado e sem fim. `null` quando não há conta para lançar.
 */
export function recurringFromSuggestion(
  item: RecurringSuggestion,
  categoryId: string,
): RecurringInput | null {
  if (item.account_id === null) return null;
  return {
    description: suggestionName(item.pattern),
    account_id: item.account_id,
    category_id: categoryId,
    amount: `-${item.amount}`,
    day: item.day,
    every_months: item.every_months,
    start: item.next,
    end: null,
  };
}

/** As sugestões prontas para virar recorrente sem escolher nada: com conta e categoria de gasto. */
export function readySuggestions(
  items: readonly RecurringSuggestion[],
  accountIds: ReadonlySet<string>,
  categoryIds: ReadonlySet<string>,
): RecurringInput[] {
  return items.flatMap((item) => {
    if (item.category_id === null || !categoryIds.has(item.category_id)) return [];
    if (item.account_id === null || !accountIds.has(item.account_id)) return [];
    const body = recurringFromSuggestion(item, item.category_id);
    return body ? [body] : [];
  });
}

function everyText(months: number): string {
  return months === 1
    ? "todo mês"
    : months === 12
      ? "todo ano"
      : `a cada ${count(months, "mês", "meses")}`;
}

/**
 * A dica do botão "Criar recorrente" de um gasto que volta: "Recorrente na conta Inter:
 * todo mês, no dia 12, a partir de jan/27." (o começo é futuro, então não é "desde").
 */
export function suggestionHint(
  item: Pick<RecurringSuggestion, "day" | "every_months" | "next">,
  accountName: string,
): string {
  return `Recorrente na conta ${accountName}: ${everyText(item.every_months)}, no dia ${item.day}, a partir de ${formatMonth(item.next)}.`;
}

/** "todo mês, no dia 5", "a cada 2 meses, no dia 20", "todo ano, no dia 10 · desde mar/26". */
export function recurrenceText(model: Pick<Recurring, "day" | "every_months" | "start" | "end">) {
  const every = everyText(model.every_months);
  const since = ` · desde ${formatMonth(model.start)}`;
  const until = model.end === null ? "" : ` · até ${formatMonth(model.end)}`;
  return `${every}, no dia ${model.day}${since}${until}`;
}

export const STATE_LABEL: Record<OccurrenceState, string> = {
  open: "A lançar",
  posted: "Lançado",
  skipped: "Pulado",
  arrived: "Já está nos lançamentos",
};

/** O lançamento só se cria a partir do dia previsto (o servidor também confere). */
export function canPost(date: string, today: string): boolean {
  return date <= today;
}

/** "2026-12-05" → "05/12". */
export function shortDate(date: string): string {
  return `${date.slice(8, 10)}/${date.slice(5, 7)}`;
}

/**
 * O valor digitado ("342,50") com o sentido do modelo (saída negativa); `null` se não
 * for um valor positivo com até 2 casas. O sentido não se troca aqui.
 */
export function customAmount(modelAmount: string, typed: string): string | null {
  const value = parseDecimalInput(typed, 2);
  if (value === null || value.startsWith("-") || /^0(\.0+)?$/.test(value)) return null;
  return modelAmount.startsWith("-") ? `-${value}` : value;
}

/** O valor sem o sinal (o sentido é o do modelo): "-356.67" → "356.67". */
export function unsignedAmount(amount: string): string {
  return amount.replace(/^-/, "");
}

/**
 * Com o que o campo de "outro valor" abre: a média sugerida, sem sinal e como se digita
 * ("356,67"). Vazio sem sugestão e com os valores ocultos: preencher mostraria o número
 * no campo, que é o que "ocultar valores" esconde.
 */
export function startingAmount(item: { suggested_amount: string | null }, hidden: boolean): string {
  if (hidden || item.suggested_amount === null) return "";
  return unsignedAmount(item.suggested_amount).replace(".", ",");
}

/**
 * O formulário de "outro valor" está à vista? Aberto com os valores visíveis, ele vem com a
 * média preenchida: se a pessoa liga "ocultar valores" depois, ele se recolhe (o texto volta
 * quando mostrar de novo), para o número não ficar à mostra no campo. Aberto já com os valores
 * ocultos, o campo começou vazio e fica.
 */
export function customFormShown(open: boolean, hidden: boolean, openedHidden: boolean): boolean {
  return open && (openedHidden || !hidden);
}

/** De onde vem o valor sugerido: a média ou, com um só lançamento, o último. */
export function suggestionLabel(launched: number): string {
  return launched === 1
    ? "Valor do último lançamento"
    : `Média dos últimos ${count(launched, "lançamento")}`;
}

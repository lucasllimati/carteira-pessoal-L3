/**
 * O lançamento por inteiro (ADR 0043): o que está no formulário, as contas ao vivo e o corpo
 * do pedido. Tudo em string decimal e centavos (`decimal.ts`), nunca `number`.
 */
import type { Entry, EntryInput, EntryRepeat, FinanceTransaction } from "./api";
import { fromCents, percentOfMoney, subtractMoney, sumMoney, toCents } from "./decimal";
import { entryOf } from "./entry-name";
import { DECIMAL_HINT, parseDecimalInput } from "./forms";
import { leftOf } from "./reconcile";
import { parseTags, tagError } from "./tags";

/** Opção de categoria: dinheiro da própria pessoa que só mudou de lugar. */
export const OWN_MONEY = "own";
export const MAX_PARTS = 10;
export const MAX_PEOPLE = 20;
export const MAX_LINKS = 30;

export type PartDraft = { category_id: string; subcategory_id: string; amount: string };
/** `value`: o valor ou a porcentagem digitada, conforme o modo. */
export type PersonDraft = { who: string; value: string; remind_on: string; note: string | null };
/** `room`: o máximo que cabe nesta ligação. */
export type LinkDraft = { other: FinanceTransaction; room: string; amount: string };
export type SplitMode = "equal" | "value" | "percent";

export type Draft = {
  direction: "in" | "out";
  account_id: string;
  posted_on: string;
  amount: string;
  name: string;
  category_id: string;
  subcategory_id: string;
  is_fixed: boolean | null;
  note: string;
  tags: string;
  reconciled: boolean;
  parts: PartDraft[];
  split: SplitMode;
  /** A pessoa também paga uma parte (só no modo igual). */
  withMe: boolean;
  people: PersonDraft[];
  links: LinkDraft[];
  repeat: "once" | EntryRepeat["kind"];
  count: string;
  number: string;
  months: string;
  end: string;
};

const ZERO = BigInt(0);
export const moneyText = (value: string) => value.replace("-", "").replace(".", ",");
const isPositive = (value: string | null): value is string =>
  value !== null && toCents(value) > ZERO;
const typed = (text: string) => {
  const value = parseDecimalInput(text, 2);
  return value === null ? null : fromCents(toCents(value));
};

export function newDraft(start: Pick<Draft, "account_id" | "posted_on"> & Partial<Draft>): Draft {
  return {
    direction: "out",
    amount: "",
    name: "",
    category_id: "",
    subcategory_id: "",
    is_fixed: null,
    note: "",
    tags: "",
    reconciled: false,
    parts: [],
    split: "equal",
    withMe: true,
    people: [],
    links: [],
    repeat: "once",
    count: "2",
    number: "1",
    months: "1",
    end: "",
    ...start,
  };
}

export function draftOf({ transaction: item, links, people }: Entry): Draft {
  return newDraft({
    direction: item.amount.startsWith("-") ? "out" : "in",
    account_id: item.account_id,
    posted_on: item.posted_on,
    amount: moneyText(item.amount),
    // Do banco sem nome próprio: o campo fica vazio, com o nome do banco de exemplo.
    name: item.title ?? (item.origin === "manual" ? item.description : ""),
    category_id: item.category_id ?? "",
    subcategory_id: item.subcategory_id ?? "",
    is_fixed: item.is_fixed,
    note: item.note ?? "",
    tags: item.tags.join(", "),
    reconciled: item.reconciled,
    parts: item.parts.map((part) => ({
      category_id: part.category_id,
      subcategory_id: part.subcategory_id ?? "",
      amount: moneyText(part.amount),
    })),
    split: people.length > 0 ? "value" : "equal",
    people: people.map(({ amount, ...person }) => ({ ...person, value: moneyText(amount) })),
    links: links.map(({ other, amount }) => ({
      other,
      room: sumMoney([leftOf(other), amount]),
      amount: moneyText(amount),
    })),
  });
}

/** Parcelas em centavos: (a 1ª, as outras); o que sobra da divisão vai na 1ª, como na API. */
export function installmentValues(total: string, count: number): [string, string] {
  const cents = toCents(total);
  const each = cents / BigInt(count);
  return [fromCents(cents - each * BigInt(count - 1)), fromCents(each)];
}

const wholeNumber = (text: string) => (/^\d{1,3}$/.test(text.trim()) ? Number(text) : 0);

/** O valor que entra na conta: o do lançamento ou, parcelado, o da parcela desta data. */
export function entryValue(draft: Draft): string | null {
  const total = typed(draft.amount);
  if (!isPositive(total)) return null;
  if (draft.repeat !== "installments") return total;
  const [count, number] = [wholeNumber(draft.count), wholeNumber(draft.number)];
  if (count < 2 || number < 1) return total;
  const [first, each] = installmentValues(total, count);
  return number === 1 ? first : each;
}

/** Quanto cada pessoa deve; `null` onde falta ou não dá para ler. */
export function peopleShares(draft: Draft): (string | null)[] {
  const value = entryValue(draft);
  if (draft.split === "equal") {
    if (value === null || draft.people.length === 0) return draft.people.map(() => null);
    const heads = BigInt(draft.people.length + (draft.withMe ? 1 : 0));
    const each = toCents(value) / heads;
    // Os centavos que sobram ficam com a pessoa; sem ela na conta, um para cada um dos primeiros.
    const extra = draft.withMe ? 0 : Number(toCents(value) % heads);
    return draft.people.map((_, i) => fromCents(each + BigInt(i < extra ? 1 : 0)));
  }
  return draft.people.map((person) => {
    const read = typed(person.value);
    if (draft.split === "value" || read === null) return read;
    return value === null ? null : percentOfMoney(value, Number(toCents(read)));
  });
}

export type Sums = {
  value: string;
  /** O que voltou (gasto) ou o que é devolução (entrada), pelas ligações. */
  linked: string;
  people: string;
  /** O que fica com a pessoa; negativo = passou do valor. */
  own: string;
  parts: string;
  /** O que fica na categoria principal. */
  rest: string;
};

const known = (values: (string | null)[]) => sumMoney(values.map((value) => value ?? "0.00"));

export function sumsOf(draft: Draft): Sums | null {
  const value = entryValue(draft);
  if (value === null) return null;
  const linked = known(draft.links.map((link) => typed(link.amount)));
  const people = draft.direction === "out" ? known(peopleShares(draft)) : "0.00";
  const parts = known(draft.parts.map((part) => typed(part.amount)));
  return {
    value,
    linked,
    people,
    own: subtractMoney(value, sumMoney([linked, people])),
    parts,
    rest: subtractMoney(value, parts),
  };
}

/** Quanto pôr numa ligação nova: o que cabe dos dois lados. */
export function linkAmount(draft: Draft, room: string): string {
  const own = sumsOf(draft)?.own ?? "0.00";
  const fits = toCents(own) < toCents(room) ? own : room;
  return toCents(fits) > ZERO ? fits : "0.00";
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);
const peopleOf = (draft: Draft) => [draft.split, draft.withMe, draft.people];
const linksOf = (draft: Draft) => draft.links.map((link) => [link.other.id, link.amount]);

export type Ready = { body: EntryInput; repeat: EntryRepeat | null };

function repeatOf(draft: Draft): EntryRepeat | null | string {
  if (draft.repeat === "once") return null;
  if (draft.repeat === "every") {
    if (draft.end && draft.end < draft.posted_on.slice(0, 7))
      return "O último mês não pode ser antes deste lançamento.";
    return { kind: "every", months: Number(draft.months), end: draft.end || null };
  }
  const [count, number] = [wholeNumber(draft.count), wholeNumber(draft.number)];
  if (count < 2) return "Diga em quantas parcelas (2 ou mais).";
  if (number < 1 || number > count) return "A parcela desta data não pode passar do total delas.";
  return { kind: "installments", count, number };
}

/**
 * O corpo do pedido, ou a frase do que falta. `saved`: o que estava gravado e como o
 * formulário abriu; pessoas e ligações só vão quando mudaram.
 */
export function readDraft(
  draft: Draft,
  saved: { item: FinanceTransaction; draft: Draft } | null,
): Ready | string {
  const byHand = saved === null || saved.item.origin === "manual";
  const name = draft.name.trim();
  const sums = sumsOf(draft);
  if (sums === null) return `Informe o valor (${DECIMAL_HINT}).`;
  if (byHand && !draft.account_id) return "Escolha a conta.";
  if (byHand && !draft.posted_on) return "Informe a data.";
  if (byHand && !name) return "Diga o que foi.";
  const tags = parseTags(draft.tags);
  const problem = tagError(tags);
  if (problem) return problem;

  const own = draft.category_id === OWN_MONEY;
  const parts = own ? [] : draft.parts;
  const amounts = parts.map((part) => typed(part.amount));
  if (parts.some((part, i) => !part.category_id || !isPositive(amounts[i])))
    return "Cada parte precisa de uma categoria e de um valor.";
  if (parts.length > 0 && !draft.category_id) return "Escolha a categoria do que sobra da compra.";
  if (parts.length > 0 && toCents(sums.rest) <= ZERO)
    return "As partes precisam somar menos que o lançamento.";

  const people = draft.direction === "out" ? draft.people : [];
  const shares = peopleShares(draft);
  if (people.some((person) => !person.who.trim())) return "Diga o nome de cada pessoa.";
  if (people.some((person) => !person.remind_on)) return "Diga quando cobrar cada pessoa.";
  if (people.some((_, i) => !isPositive(shares[i]))) return "Diga quanto cada pessoa deve.";
  if (
    draft.links.some((link) => {
      const amount = typed(link.amount);
      return !isPositive(amount) || toCents(amount) > toCents(link.room);
    })
  )
    return "Confira o valor de cada ligação: ele não pode passar do que sobra do outro lado.";
  if (toCents(sums.own) < ZERO)
    return people.length > 0
      ? "As pessoas e as devoluções somam mais que o gasto."
      : "As ligações somam mais que o lançamento.";

  const repeat = saved === null ? repeatOf(draft) : null;
  if (typeof repeat === "string") return repeat;

  const total = typed(draft.amount) ?? "0.00";
  const signed = draft.direction === "out" ? `-${total}` : total;
  // À mão e sem nome próprio, o campo é a própria descrição.
  const described = saved !== null && (saved.item.origin !== "manual" || saved.item.title !== null);
  const changed = saved !== null && signed !== saved.item.amount;
  const sendPeople =
    saved === null
      ? people.length > 0
      : !same(peopleOf(draft), peopleOf(saved.draft)) || (changed && people.length > 0);
  const sendLinks =
    saved === null ? draft.links.length > 0 : !same(linksOf(draft), linksOf(saved.draft));
  return {
    repeat,
    body: {
      base: byHand
        ? {
            account_id: draft.account_id,
            posted_on: draft.posted_on,
            amount: signed,
            description: described ? saved.item.description : name,
          }
        : null,
      title: described ? name || null : null,
      category_id: own ? null : draft.category_id || null,
      subcategory_id: own ? null : draft.subcategory_id || null,
      is_fixed: draft.is_fixed,
      note: draft.note.trim() || null,
      tags,
      reconciled: draft.reconciled,
      parts: parts.map((part, i) => ({
        category_id: part.category_id,
        subcategory_id: part.subcategory_id || null,
        amount: amounts[i] ?? "0.00",
      })),
      people: sendPeople
        ? people.map((person, i) => ({
            who: person.who.trim(),
            amount: shares[i] ?? "0.00",
            remind_on: person.remind_on,
            note: person.note,
          }))
        : null,
      links: sendLinks
        ? draft.links.map((link) => ({ other_id: link.other.id, amount: typed(link.amount) }))
        : null,
    },
  };
}

/** O nome para títulos e para a garantia. */
export const draftName = (draft: Draft, item: FinanceTransaction | null) =>
  draft.name.trim() || (item ? entryOf(item).name : "");

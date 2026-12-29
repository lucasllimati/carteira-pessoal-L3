/**
 * O lançamento por inteiro (ADR 0043): o que está no formulário, as contas ao vivo e o corpo
 * do pedido. Tudo em string decimal e centavos (`decimal.ts`), nunca `number`.
 */
import type {
  Entry,
  EntryDebt,
  EntryInput,
  EntryRepeat,
  FinanceTransaction,
  MissingEntry,
  Payable,
  PaymentWay,
} from "./api";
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
export const MAX_DEBTS = 20;

export type PartDraft = { category_id: string; subcategory_id: string; amount: string };
/** `value`: o valor ou a porcentagem digitada, conforme o modo. */
export type PersonDraft = { who: string; value: string; remind_on: string; note: string | null };
/** `room`: o máximo que cabe nesta ligação. */
export type LinkDraft = {
  other: FinanceTransaction;
  room: string;
  amount: string;
  /** De quem é este dinheiro: abateu `paid` do que a pessoa devia, e volta se a ligação sair. */
  payer?: { person: PersonDraft; paid: string };
};
/** O outro lado que ainda não está no app, enquanto a pessoa preenche e depois de adicionado. */
export type MissingDraft = {
  name: string;
  amount: string;
  posted_on: string;
  account_id: string;
  category_id: string;
  subcategory_id: string;
  note: string;
  who: string;
  /** A compra está dentro de um pagamento de fatura que já conta como gasto. */
  within: boolean;
  payment: { id: string; name: string; posted_on: string; room: string } | null;
  /** O que não voltou: gasto da própria pessoa ou ainda a receber. */
  rest: "mine" | "owed";
  remind_on: string;
};
/** Uma compra de outra pessoa que este dinheiro paga; `id` nulo: ainda não anotada. */
export type DebtDraft = {
  id: string | null;
  who: string;
  note: string;
  bought_on: string;
  /** Vazio numa compra só = o valor inteiro. */
  amount: string;
};
export type SplitMode = "equal" | "value" | "percent";

/**
 * O que é este dinheiro: da pessoa, dividido com alguém, pagamento do que ela devia, devolução,
 * só mudou de conta ou pagamento de fatura. Decide o que a janela mostra e o que vale ao salvar.
 */
export type Purpose = "mine" | "people" | "owed" | "refund" | "moved" | "card";

export type Draft = {
  purpose: Purpose;
  /** A outra conta (ou o cartão), quando o dinheiro só mudou de lugar. */
  move_to: string;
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
  /** Os que serão criados ao salvar, já ligados. */
  created: MissingDraft[];
  /** O que está sendo preenchido agora. */
  missing: MissingDraft | null;
  reference_on: string;
  reminder: string;
  reminder_on: string;
  /** A forma dita pela pessoa; "auto" = a do texto do banco. */
  paid_with: PaymentWay | "auto";
  related: string[];
  debts: DebtDraft[];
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
    purpose: "mine",
    move_to: "",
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
    created: [],
    missing: null,
    reference_on: "",
    reminder: "",
    reminder_on: "",
    paid_with: "auto",
    related: [],
    debts: [],
    repeat: "once",
    count: "2",
    number: "1",
    months: "1",
    end: "",
    ...start,
  };
}

export function draftOf({ transaction: item, links, people, debts }: Entry): Draft {
  const out = item.amount.startsWith("-");
  const tied = links.length > 0;
  const purpose = out
    ? debts.length > 0
      ? "owed"
      : tied || people.length > 0 || item.own_share !== null
        ? "people"
        : "mine"
    : tied
      ? "refund"
      : "mine";
  return newDraft({
    purpose: item.transfer_id === null ? purpose : "mine",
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
    reference_on: item.reference_on ?? "",
    reminder: item.reminder ?? "",
    reminder_on: item.reminder_on ?? "",
    paid_with: item.paid_with ?? "auto",
    related: item.related,
    debts: debts.map((debt) => ({
      id: debt.id,
      who: debt.who,
      note: debt.note ?? "",
      bought_on: debt.bought_on ?? "",
      amount: moneyText(debt.amount),
    })),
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

/**
 * A resposta mudou: o que não combina com a nova sai do formulário. `start` é como ele abriu,
 * para o que estava gravado voltar se a pessoa voltar atrás.
 */
export function withPurpose(
  draft: Draft,
  purpose: Purpose,
  start: Draft,
  neutral: (category: string) => boolean,
): Draft {
  const counts = purpose !== "moved" && purpose !== "card";
  const shared = purpose === "people" || purpose === "refund";
  const fits = (category: string) =>
    category !== "" && purpose !== "card" && neutral(category) !== counts;
  const category = [draft, start].find((d) => fits(d.category_id));
  return {
    ...draft,
    purpose,
    move_to: "",
    missing: null,
    category_id: category?.category_id ?? "",
    subcategory_id: category?.subcategory_id ?? "",
    parts: counts ? draft.parts : [],
    people: purpose !== "people" ? [] : draft.people.length > 0 ? draft.people : start.people,
    links: !shared ? [] : draft.links.length > 0 ? draft.links : start.links,
    created: shared ? draft.created : [],
    debts: purpose !== "owed" ? [] : start.debts.length > 0 ? start.debts : [newDebt()],
  };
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

const existingLinks = (draft: Draft) => known(draft.links.map((link) => typed(link.amount)));

/** Quanto cada um dos que serão criados leva do que as outras ligações deixam, na ordem. */
function createdLinks(draft: Draft, value: string): string[] {
  const people = draft.direction === "out" ? known(peopleShares(draft)) : "0.00";
  let left = toCents(subtractMoney(value, sumMoney([existingLinks(draft), people])));
  return draft.created.map((item) => {
    const wanted = toCents(typed(item.amount) ?? "0.00");
    const got = left <= ZERO ? ZERO : wanted < left ? wanted : left;
    left -= got;
    return fromCents(got);
  });
}

export function sumsOf(draft: Draft): Sums | null {
  const value = entryValue(draft);
  if (value === null) return null;
  const linked = sumMoney([existingLinks(draft), ...createdLinks(draft, value)]);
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

export const newDebt = (): DebtDraft => ({
  id: null,
  who: "",
  note: "",
  bought_on: "",
  amount: "",
});
const blankDebt = (debt: DebtDraft) =>
  debt.id === null && !debt.who.trim() && !debt.note.trim() && !debt.amount.trim();

/** O que deste pagamento ainda não tem dívida, em decimal; `null` = nada. */
export function debtsLeft(draft: Draft): string | null {
  const total = typed(draft.amount);
  if (!isPositive(total)) return null;
  const left = subtractMoney(total, known(draft.debts.map((debt) => typed(debt.amount))));
  return toCents(left) > ZERO ? left : null;
}

/** Junta uma dívida já anotada, com o que cabe no pagamento; a linha em branco dá lugar a ela. */
export function linkDebt(draft: Draft, item: Payable): DebtDraft[] {
  const debts = draft.debts.filter((debt) => !blankDebt(debt));
  const left = debtsLeft({ ...draft, debts });
  const amount = left !== null && toCents(left) < toCents(item.amount) ? left : item.amount;
  return [
    ...debts,
    {
      id: item.id,
      who: item.who,
      note: item.note ?? "",
      bought_on: item.bought_on ?? "",
      amount: moneyText(amount),
    },
  ];
}

/** As dívidas para gravar, ou a frase do que falta. */
function debtsBody(draft: Draft): EntryDebt[] | string {
  if (draft.purpose !== "owed") return [];
  const debts = draft.debts.length > 1 ? draft.debts.filter((d) => !blankDebt(d)) : draft.debts;
  if (debts.length === 0) return "Diga que compra este dinheiro pagou.";
  if (debts.some((debt) => debt.id === null && !debt.who.trim()))
    return "Diga quem comprou para você.";
  const total = typed(draft.amount) ?? "0.00";
  // Uma compra só, sem valor: é o pagamento inteiro.
  const amounts = debts.map((debt) =>
    debts.length === 1 && !debt.amount.trim() ? total : typed(debt.amount),
  );
  if (amounts.some((amount) => !isPositive(amount))) return "Diga quanto foi cada compra.";
  if (toCents(known(amounts)) > toCents(total)) return "As compras somam mais que o pagamento.";
  return debts.map((debt, i) => ({
    id: debt.id,
    who: debt.id === null ? debt.who.trim() : null,
    note: debt.id === null ? debt.note.trim() || null : null,
    bought_on: debt.id === null ? debt.bought_on || null : null,
    amount: amounts[i] ?? "0.00",
  }));
}

/** O formulário do outro lado que falta, com o que já se sabe. */
export function newMissing(
  draft: Draft,
  start: Pick<MissingDraft, "account_id"> & Partial<MissingDraft>,
): MissingDraft {
  const own = sumsOf(draft)?.own ?? "0.00";
  return {
    name: "",
    amount: toCents(own) > ZERO ? moneyText(own) : "",
    posted_on: draft.reference_on || draft.posted_on,
    category_id: "",
    subcategory_id: "",
    note: "",
    who: "",
    within: false,
    payment: null,
    rest: "mine",
    remind_on: "",
    ...start,
  };
}

/** O que sobra da compra depois desta devolução; `null` = nada ou não dá para ler. */
export function missingRest(draft: Draft, item: MissingDraft): string | null {
  const [amount, own] = [typed(item.amount), sumsOf(draft)?.own];
  if (!isPositive(amount) || own === undefined) return null;
  const rest = subtractMoney(amount, toCents(own) > ZERO ? own : "0.00");
  return toCents(rest) > ZERO ? rest : null;
}

/** O que falta preencher, ou `null` se já dá para adicionar. */
export function missingProblem(draft: Draft, item: MissingDraft): string | null {
  const out = draft.direction === "in"; // quem devolve é a entrada: falta o gasto
  const amount = typed(item.amount);
  if (!item.name.trim()) return out ? "Diga o que foi a compra." : "Diga de onde veio o dinheiro.";
  if (!isPositive(amount)) return `Informe o valor (${DECIMAL_HINT}).`;
  if (!item.posted_on) return "Informe a data.";
  if (!item.account_id) return "Escolha a conta ou o cartão.";
  if (toCents(sumsOf(draft)?.own ?? "0.00") <= ZERO)
    return "O valor inteiro já está ligado: tire ou diminua uma ligação antes.";
  if (item.within && item.payment === null) return "Escolha o pagamento da fatura.";
  if (item.within && item.payment && toCents(amount) > toCents(item.payment.room))
    return "A compra é maior do que sobra nesse pagamento.";
  if (missingRest(draft, item) !== null && item.rest === "owed") {
    if (!item.who.trim()) return "Diga quem ainda te deve o resto.";
    if (!item.remind_on) return "Diga quando cobrar o resto.";
  }
  return null;
}

function missingBody(draft: Draft): MissingEntry[] {
  const links = createdLinks(draft, entryValue(draft) ?? "0.00");
  return draft.created.map((item, i) => {
    const amount = typed(item.amount) ?? "0.00";
    const owed = item.rest === "owed" && toCents(amount) > toCents(links[i]);
    return {
      account_id: item.account_id,
      posted_on: item.posted_on,
      amount,
      description: item.name.trim(),
      link: links[i],
      category_id: item.category_id || null,
      subcategory_id: item.subcategory_id || null,
      note: item.note.trim() || null,
      who: item.who.trim() || null,
      rest_on: owed ? item.remind_on : null,
      payment_id: item.within ? (item.payment?.id ?? null) : null,
    };
  });
}

/** Quanto pôr numa ligação nova: o que cabe dos dois lados. */
export function linkAmount(draft: Draft, room: string): string {
  const own = sumsOf(draft)?.own ?? "0.00";
  const fits = toCents(own) < toCents(room) ? own : room;
  return toCents(fits) > ZERO ? fits : "0.00";
}

const words = (text: string) =>
  text
    .normalize("NFD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((word) => word.length > 2);

/** Qual das pessoas pagou com esta entrada: a do nome, ou a única se não sobra parte da dona. */
function payerOf(draft: Draft, other: FinanceTransaction): number {
  if (draft.direction !== "out") return -1;
  const shares = peopleShares(draft);
  const text = new Set(words(`${other.title ?? ""} ${other.description}`));
  const owing = draft.people.flatMap((_, i) => (isPositive(shares[i]) ? [i] : []));
  const named = owing.filter((i) => {
    const [first] = words(draft.people[i].who);
    return first !== undefined && text.has(first);
  });
  if (named.length === 1) return named[0];
  const full = toCents(sumsOf(draft)?.own ?? "0.00") <= ZERO;
  return full && owing.length === 1 ? owing[0] : -1;
}

/** Cabe ligar esta entrada: sobra valor no lançamento ou ela paga o que alguém deve. */
export const canLink = (draft: Draft, other: FinanceTransaction) =>
  toCents(sumsOf(draft)?.own ?? "0.00") > ZERO || payerOf(draft, other) >= 0;

/** Cada pessoa com o valor dela por extenso: a conta deixa de ser por partes. */
const byValue = (draft: Draft) => {
  const shares = peopleShares(draft);
  return draft.people.map((person, i) => ({ ...person, value: moneyText(shares[i] ?? "0.00") }));
};

/** Liga uma entrada. Se é de quem devia, ela paga a dívida: a pessoa sai da lista ou deve menos. */
export function linkTo(draft: Draft, other: FinanceTransaction, room: string): Partial<Draft> {
  const index = payerOf(draft, other);
  if (index < 0)
    return { links: [...draft.links, { other, room, amount: moneyText(linkAmount(draft, room)) }] };
  const people = byValue(draft);
  const person = people[index];
  const share = peopleShares(draft)[index] ?? "0.00";
  const amount = toCents(share) < toCents(room) ? share : room;
  const left = subtractMoney(share, amount);
  return {
    split: "value",
    people:
      toCents(left) > ZERO
        ? people.map((p, i) => (i === index ? { ...p, value: moneyText(left) } : p))
        : people.filter((_, i) => i !== index),
    links: [
      ...draft.links,
      { other, room, amount: moneyText(amount), payer: { person, paid: amount } },
    ],
  };
}

/** Tira a ligação `index`; o que ela tinha pago volta a ser devido. */
export function unlinkFrom(draft: Draft, index: number): Partial<Draft> {
  const { payer } = draft.links[index];
  const links = draft.links.filter((_, i) => i !== index);
  if (!payer) return { links };
  const people = byValue(draft);
  const at = people.findIndex((p) => p.who === payer.person.who);
  return {
    links,
    split: "value",
    people:
      at < 0
        ? [...people, { ...payer.person, value: moneyText(payer.paid) }]
        : people.map((p, i) =>
            i === at
              ? { ...p, value: moneyText(sumMoney([typed(p.value) ?? "0.00", payer.paid])) }
              : p,
          ),
  };
}

/** O que sobra da entrada e o app trata como troco (até R$ 5 e 5% dela); `null` = nada. */
export function changeOf(link: LinkDraft): string | null {
  const left = toCents(subtractMoney(link.room, typed(link.amount) ?? "0.00"));
  const small = left <= BigInt(500) && left * BigInt(20) <= toCents(link.room);
  return left > ZERO && small ? fromCents(left) : null;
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
const remindOf = (draft: Draft | null) => ({
  text: draft?.reminder.trim() ?? "",
  on: draft?.reminder_on || null,
});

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
  if (draft.purpose === "card" && !draft.move_to) return "Escolha o cartão da fatura.";
  if (draft.purpose === "moved" && !draft.move_to && !draft.category_id)
    return draft.direction === "out"
      ? "Diga para onde foi o dinheiro."
      : "Diga de onde veio o dinheiro.";
  const tags = parseTags(draft.tags);
  const problem = tagError(tags);
  if (problem) return problem;
  if (draft.reminder_on && !draft.reminder.trim()) return "Escreva o que lembrar neste dia.";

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
  if (draft.missing !== null)
    return "Falta adicionar (ou cancelar) o lançamento que você está preenchendo nas devoluções.";
  const missing = missingBody(draft);
  if (missing.some((item) => !isPositive(item.link)))
    return "Não sobra valor para o lançamento novo: tire ou diminua uma ligação.";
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

  const debts = debtsBody(draft);
  if (typeof debts === "string") return debts;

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
        ? draft.links.map((link) => ({
            other_id: link.other.id,
            amount: typed(link.amount),
            ...(link.payer ? { who: link.payer.person.who.trim() || null } : {}),
          }))
        : null,
      missing,
      reference_on: draft.reference_on || null,
      reminder: same(remindOf(draft), remindOf(saved?.draft ?? null)) ? null : remindOf(draft),
      paid_with: draft.paid_with === (saved?.draft.paid_with ?? "auto") ? null : draft.paid_with,
      related: same(draft.related, saved?.draft.related ?? []) ? null : draft.related,
      debts:
        saved === null
          ? debts.length > 0
            ? debts
            : null
          : same(draft.debts, saved.draft.debts)
            ? null
            : debts,
    },
  };
}

/** O nome para títulos e para a garantia. */
export const draftName = (draft: Draft, item: FinanceTransaction | null) =>
  draft.name.trim() || (item ? entryOf(item).name : "");
